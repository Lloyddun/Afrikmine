# api/withdrawals.py
import os
import requests
from flask import Blueprint, jsonify, request, current_app, url_for
from flask_jwt_extended import jwt_required, get_jwt_identity
from .models import db, User, Transaction, TransactionType, TransactionStatus, WithdrawalRequest
from datetime import datetime, time

withdrawals_blueprint = Blueprint('withdrawals', __name__)

@withdrawals_blueprint.route('/withdraw', methods=['POST'])
@jwt_required()
def withdraw():
    """
    Allows a user to request a withdrawal through Money Fusion.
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

    MINIMUM_WITHDRAWAL = 6000
    if amount < MINIMUM_WITHDRAWAL:
        return jsonify({
            "msg": f"Le montant de votre retrait ({amount:,.0f} FCFA) est inférieur au minimum requis de {MINIMUM_WITHDRAWAL:,.0f} FCFA."
        }), 400

    user = User.query.get(current_user_id)
    if not user:
        return jsonify({"msg": "Utilisateur non trouvé."}), 404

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

    # --- Money Fusion Payout API Integration ---
    mf_api_url = "https://pay.moneyfusion.net/api/v1/withdraw"
    headers = {
        "Content-Type": "application/json",
        "moneyfusion-private-key": current_app.config['MONEY_FUSION_PRIVATE_KEY']
    }
    payload = {
        "countryCode": country_code,
        "phone": phone_number,
        "amount": amount,
        "withdraw_mode": withdraw_mode,
        "webhook_url": url_for('withdrawals.withdraw_callback', _external=True)
    }

    try:
        response = requests.post(mf_api_url, json=payload, headers=headers)
        response_data = response.json()

        if response.status_code == 200 and response_data.get("statut"):
            token = response_data.get("tokenPay")
            new_transaction.reference_id = token
            db.session.commit()
            return jsonify({"msg": "Votre demande de retrait a été soumise avec succès."}), 201
        else:
            # Refund the user's balance
            user.main_balance += total_to_deduct
            db.session.commit()
            return jsonify({"msg": "Échec de la soumission de la demande de retrait.", "error": response_data.get("message")}), 500
    except requests.exceptions.RequestException as e:
        # Refund the user's balance
        user.main_balance += total_to_deduct
        db.session.commit()
        return jsonify({"msg": "Erreur de communication avec le service de paiement."}), 500

@withdrawals_blueprint.route('/withdraw/callback', methods=['POST'])
def withdraw_callback():
    """
    Webhook to handle withdrawal status updates from Money Fusion.
    """
    data = request.get_json()
    token = data.get("tokenPay")
    event = data.get("event")

    if not token or not event:
        return jsonify({"msg": "Données invalides"}), 400

    transaction = Transaction.query.filter_by(reference_id=token, transaction_type=TransactionType.WITHDRAWAL).first()
    if not transaction:
        return jsonify({"msg": "Transaction non trouvée"}), 404

    withdrawal_request = WithdrawalRequest.query.filter_by(transaction_id=transaction.id).first()
    user = User.query.get(transaction.user_id)

    if event == "payout.session.completed":
        transaction.status = TransactionStatus.COMPLETED
        if withdrawal_request:
            withdrawal_request.status = TransactionStatus.COMPLETED
    elif event == "payout.session.cancelled":
        transaction.status = TransactionStatus.FAILED
        if withdrawal_request:
            withdrawal_request.status = TransactionStatus.FAILED
        if user:
            # Refund amount + 15% fee
            fee = transaction.amount * 0.15
            total_to_refund = transaction.amount + fee
            user.main_balance += total_to_refund

    db.session.commit()
    return jsonify({"msg": "Webhook traité"}), 200
