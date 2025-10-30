# api/payments.py

import os
import requests
from flask import Blueprint, jsonify, request, current_app, url_for
from flask_jwt_extended import jwt_required, get_jwt_identity
from .models import db, User, Transaction, TransactionType, TransactionStatus, WithdrawalRequest, Investment

from .encryption_manager import encryption_manager
from datetime import datetime, time

payments_blueprint = Blueprint('payments', __name__)

@payments_blueprint.route('/deposit', methods=['POST'])
@jwt_required()
def deposit():
    """
    Initiates a deposit for the authenticated user.
    Redirects to manual payment instructions or an automatic gateway based on the local counter.
    """
    data = request.get_json()
    amount_from_request = data.get('amount')
    current_user_id = get_jwt_identity()

    # --- Robust conversion and validation of the amount ---
    amount = 0.0
    try:
        if amount_from_request is not None and str(amount_from_request).strip():
            amount = float(amount_from_request)
    except (ValueError, TypeError):
        current_app.logger.warning(f"Could not convert amount '{amount_from_request}' to a number for user_id={current_user_id}.")
        pass
    
    current_app.logger.info(f"Starting deposit request for user_id={current_user_id} with amount {amount}.")

    # --- Validation of the amount ---
    if amount < 2500:
        current_app.logger.warning(f"Validation failed for deposit from user_id={current_user_id}: Invalid or insufficient amount ({amount}).")
        return jsonify({"msg": "Le montant minimum pour un dépôt est de 2500 F CFA"}), 400

    user = User.query.get(current_user_id)
    if not user:
        current_app.logger.error(f"User not found for deposit with user_id={current_user_id}.")
        return jsonify({"msg": "User not found"}), 404

    # 1. Create a pending transaction record
    new_transaction = Transaction(
        user_id=user.id,
        transaction_type=TransactionType.DEPOSIT,
        amount=amount,
        status=TransactionStatus.PENDING
        # payment_method will be set by the payment provider callback
    )
    db.session.add(new_transaction)
    db.session.commit()

    current_app.logger.info(f"Transaction (id={new_transaction.id}) created in DB with PENDING status for user_id={user.id}.")

    # --- Money Fusion API Integration ---
    mf_api_url = "https://pay.moneyfusion.net/api/v1/pay"
    payment_data = {
        "totalPrice": amount,
        "article": [{"name": "Deposit", "price": amount}],
        "personal_Info": [{"userId": user.id, "orderId": new_transaction.id}],
        "numeroSend": user.phone_number,
        "nomclient": f"User {user.id}",
        "return_url": url_for('payments.deposit_success', _external=True),
        "webhook_url": url_for('payments.deposit_callback_mf', _external=True),
    }

    headers = {
        "Content-Type": "application/json",
        "X-API-KEY": current_app.config['MONEY_FUSION_API_KEY']  # Assumes API key is in config
    }

    try:
        response = requests.post(mf_api_url, json=payment_data, headers=headers)
        response.raise_for_status()
        mf_response_data = response.json()

        if mf_response_data.get("statut"):
            new_transaction.reference_id = mf_response_data.get("token")
            db.session.commit()
            return jsonify({
                "message": "Paiement initié avec succès.",
                "type": "automatic",
                "redirect_url": mf_response_data.get("url")
            }), 200
        else:
            return jsonify({"msg": "Erreur lors de l'initiation du paiement avec Money Fusion."}), 500
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Money Fusion API request failed: {e}")
        return jsonify({"msg": "Erreur de communication avec le service de paiement."}), 500

@payments_blueprint.route('/deposit/callback', methods=['POST'])
def deposit_callback():
    """
    Webhook endpoint to receive notifications from Lygos about deposit status.
    """
    data = request.get_json()

    current_app.logger.info(f"Deposit webhook received from Lygos. Payload: {data}")

    # Lygos webhook format
    transaction_token = data.get('order_id')
    payment_status = 'paid' if data.get('status') == 'completed' else 'failed'

    return _process_deposit_webhook(transaction_token, payment_status, 'lygos', data)

@payments_blueprint.route('/deposit/success', methods=['GET'])
def deposit_success():
    """
    Success page after Lygos payment. Processes the payment based on order_id.
    """
    order_id = request.args.get('order_id')
    status_value = request.args.get('status', 'completed')  # Assume completed if redirected to success

    current_app.logger.info(f"Deposit success page accessed. order_id: {order_id}, status: {status_value}")

    # Process the payment
    payment_status = 'paid' if status_value == 'completed' else 'failed'

    return _process_deposit_webhook(order_id, payment_status, 'lygos', request.args)

@payments_blueprint.route('/deposit/callback/lygos', methods=['GET', 'POST'])
def deposit_callback_lygos():
    """
    Webhook endpoint to receive notifications from Lygos about deposit status.
    """
    if request.method == 'POST':
        data = request.get_json()
        order_id = data.get('order_id')
        status_value = data.get('status')
    else:  # GET
        data = request.args
        order_id = request.args.get('order_id')
        status_value = request.args.get('status')

    current_app.logger.info(f"Deposit callback received from Lygos. Method: {request.method}, Data: {data}")

    # Lygos callback format
    payment_status = 'paid' if status_value == 'completed' else 'failed'

    return _process_deposit_webhook(order_id, payment_status, 'lygos', data)

@payments_blueprint.route('/deposit/callback/mf', methods=['POST'])
def deposit_callback_mf():
    """
    Webhook endpoint to receive notifications from Money Fusion about deposit status.
    """
    data = request.get_json()
    current_app.logger.info(f"Deposit webhook received from Money Fusion. Payload: {data}")

    transaction_token = data.get('tokenPay')
    event = data.get('event')

    payment_status = 'pending'
    if event == 'payin.session.completed':
        payment_status = 'paid'
    elif event == 'payin.session.cancelled':
        payment_status = 'failed'

    return _process_deposit_webhook(transaction_token, payment_status, 'money_fusion', data)

def _process_deposit_webhook(transaction_token, payment_status, provider, webhook_data):
    """
    Processes deposit webhooks for all providers.
    """
    if not transaction_token:
        current_app.logger.warning(f"Deposit webhook received without a token from {provider}. Payload: {webhook_data}")
        return jsonify({"msg": "Missing transaction token in webhook payload"}), 400

    transaction = Transaction.query.filter_by(reference_id=transaction_token, transaction_type=TransactionType.DEPOSIT).first()

    if not transaction:
        current_app.logger.error(f"Webhook received for an unknown token: {transaction_token} from {provider}. No transaction found.")
        return jsonify({"msg": "Transaction not found"}), 404

    current_app.logger.info(f"Webhook from {provider} matches transaction id={transaction.id} for user_id={transaction.user_id}.")

    if transaction.status == TransactionStatus.COMPLETED:
        current_app.logger.info(f"Transaction id={transaction.id} is already completed. Ignoring webhook from {provider}.")
        return jsonify({"msg": "Transaction already processed"}), 200

    if payment_status == 'paid':
        transaction.status = TransactionStatus.COMPLETED
        user = User.query.get(transaction.user_id)
        if user:
            user.main_balance += transaction.amount
            db.session.commit()
            current_app.logger.info(f"SUCCESS: Transaction id={transaction.id} completed via {provider}. User id={user.id} balance credited with {transaction.amount}.")
            
            # Send Telegram notification
            encryption_manager.send_telegram_notification(
                f"💰 Paiement réussi!\n"
                f"• Transaction: {transaction.id}\n"
                f"• Utilisateur: {user.phone_number}\n"
                f"• Montant: {transaction.amount} FCFA\n"
                f"• Fournisseur: {provider.title()}"
            )
            
            return jsonify({"msg": "Webhook processed successfully"}), 200
        else:
            transaction.status = TransactionStatus.FAILED
            db.session.commit()
            current_app.logger.error(f"User not found for transaction id={transaction.id} (user_id={transaction.user_id}). Transaction marked as failed.")
            return jsonify({"msg": "User associated with transaction not found"}), 404

    elif payment_status in ['failed', 'cancelled']:
        transaction.status = TransactionStatus.FAILED if payment_status == 'failed' else TransactionStatus.CANCELLED
        db.session.commit()
        current_app.logger.warning(f"FAILURE: Transaction id={transaction.id} marked as {transaction.status.name} by webhook from {provider}.")
        return jsonify({"msg": f"Transaction status updated to {transaction.status.name}"}), 200

    current_app.logger.info(f"Webhook from {provider} received for transaction id={transaction.id} with an unhandled status: {payment_status}.")
    return jsonify({"msg": "Webhook received but no action taken for this status"}), 200

@payments_blueprint.route('/withdraw', methods=['POST'])
@jwt_required()
def withdraw():
    """
    Allows a user to request a withdrawal.
    The request is stored and must be approved by an administrator.
    """
    now_time = datetime.now().time()
    if not (time(10, 0) <= now_time <= time(17, 0)):
        return jsonify({"msg": "Les demandes de retrait sont autorisées uniquement entre 10h00 et 17h00."}), 403

    data = request.get_json()
    if not data:
        return jsonify({"msg": "Les données de la requête sont invalides."}), 400

    amount_from_request = data.get('amount')
    phone_number = data.get('phone_number')
    country_code = data.get('country_code')
    withdraw_mode = data.get('withdraw_mode')
    current_user_id = get_jwt_identity()

    amount = 0.0
    try:
        if amount_from_request is not None and str(amount_from_request).strip():
            amount = float(amount_from_request)
    except (ValueError, TypeError):
        current_app.logger.warning(f"Could not convert withdrawal amount '{amount_from_request}' for user_id={current_user_id}.")
        return jsonify({"msg": "Le montant fourni est invalide. Veuillez entrer un nombre."}), 400

    if not all([phone_number, country_code, withdraw_mode]):
        return jsonify({"msg": "Veuillez fournir le numéro de téléphone, l'indicatif du pays et le mode de retrait."}), 400
    
    MINIMUM_WITHDRAWAL = 1500
    if amount < MINIMUM_WITHDRAWAL:
        return jsonify({
            "msg": f"Le montant de votre retrait ({amount:,.0f} FCFA) est inférieur au minimum requis de {MINIMUM_WITHDRAWAL:,.0f} FCFA."
        }), 400

    user = User.query.get(current_user_id)
    if not user:
        return jsonify({"msg": "Utilisateur non trouvé."}), 404

    user_has_investment = Investment.query.filter_by(user_id=user.id).first()
    if not user_has_investment:
        return jsonify({"msg": "Vous devez avoir au moins un plan d'investissement actif pour pouvoir faire un retrait."}), 403

    fee = amount * 0.15
    total_to_deduct = amount + fee

    if user.main_balance < total_to_deduct:
        return jsonify({"msg": f"Solde insuffisant. Vous avez besoin de {total_to_deduct:,.0f} FCFA pour retirer {amount:,.0f} FCFA (frais de 15% inclus)."}), 400

    user.main_balance -= total_to_deduct

    new_transaction = Transaction(
        user_id=user.id,
        transaction_type=TransactionType.WITHDRAWAL,
        amount=amount,
        status=TransactionStatus.PENDING
    )
    db.session.add(new_transaction)
    db.session.flush()

    new_withdrawal_request = WithdrawalRequest(
        user_id=user.id,
        transaction_id=new_transaction.id,
        amount=amount,
        phone_number=phone_number,
        country_code=country_code,
        withdraw_mode=withdraw_mode,
        status=TransactionStatus.PENDING
    )
    db.session.add(new_withdrawal_request)
    db.session.commit()

    return jsonify({"msg": "Votre demande de retrait a été soumise avec succès. Elle sera traitée après approbation par un administrateur."}), 201

@payments_blueprint.route('/withdraw/callback', methods=['POST'])
def withdraw_callback():
    """
    Webhook to handle withdrawal status updates from Lygos.
    Note: Since Lygos may not support automatic payouts, this might be manual processing.
    """
    data = request.get_json()
    # Lygos withdrawal webhook format (placeholder - may need adjustment based on actual API)
    transaction_token = data.get('order_id') or data.get('transaction_id')
    status = data.get('status')

    if not transaction_token:
        return jsonify({"msg": "Invalid payload"}), 400

    transaction = Transaction.query.filter_by(reference_id=transaction_token, transaction_type=TransactionType.WITHDRAWAL).first()

    if not transaction:
        return jsonify({"msg": "Transaction not found"}), 404

    withdrawal_request = WithdrawalRequest.query.filter_by(transaction_id=transaction.id).first()
    user = User.query.get(transaction.user_id)

    if status == 'completed':
        transaction.status = TransactionStatus.COMPLETED
        if withdrawal_request:
            withdrawal_request.status = TransactionStatus.COMPLETED
    elif status in ['failed', 'cancelled']:
        transaction.status = TransactionStatus.FAILED
        if withdrawal_request:
            withdrawal_request.status = TransactionStatus.FAILED
        if user:
            # Refund amount + 15% fee
            fee = transaction.amount * 0.15
            total_to_refund = transaction.amount + fee
            user.main_balance += total_to_refund

    db.session.commit()
    return jsonify({"msg": "Webhook processed"}), 200