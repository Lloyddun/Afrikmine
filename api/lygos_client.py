# api/lygos_client.py

import os
import requests
import json
from flask import current_app, url_for
from typing import Optional, Dict, Any


class LygosClient:
    def __init__(self):
        # Configuration Lygos
        self.api_key = os.getenv(
            "LYGOS_API_KEY", "lygosapp-552bc86a-1e27-425e-b18e-bc8decc2e60a"
        )
        self.create_gateway_url = "https://api.lygosapp.com/v1/gateway"
        self.get_payin_status_url = "https://api.lygosapp.com/v1/gateway/payin/"
        self.shop_name = "NEBS"

        # URL de base pour les webhooks
        self.webhook_base_url = "https://thenebs-invests.hf.space"

    def create_deposit(self, amount, user_id, user_phone, transaction_id):
        """
        Creates a deposit (payment) request using Lygos API.
        """
        try:
            import time

            timestamp_short = str(int(time.time()))[-6:]
            order_id = f"LYGOSD{user_id}{transaction_id}{timestamp_short}"

            payload = {
                "amount": int(amount),
                "shop_name": self.shop_name,
                "message": f"Dépôt NEBS Invest - Utilisateur {user_id}",
                "order_id": order_id,
                "success_url": url_for("payments.deposit_success", _external=True),
                "failure_url": url_for("payments.deposit_success", _external=True),
            }

            headers = {"api-key": self.api_key, "Content-Type": "application/json"}

            current_app.logger.info(f"--- Requête Lygos Create Gateway ---")
            current_app.logger.info(f"URL: {self.create_gateway_url}")
            current_app.logger.info(
                f"Headers: {{'api-key': 'LYGOS_API_KEY_HIDDEN', 'Content-Type': 'application/json'}}"
            )
            current_app.logger.info(f"Payload: {json.dumps(payload, indent=2)}")

            response = requests.post(
                self.create_gateway_url, headers=headers, json=payload, timeout=30
            )
            response.raise_for_status()
            response_data = response.json()

            current_app.logger.info(f"--- Réponse Lygos Create Gateway ---")
            current_app.logger.info(f"Status Code: {response.status_code}")
            current_app.logger.info(f"Body: {json.dumps(response_data, indent=2)}")

            payment_link = response_data.get("link")

            if payment_link:
                current_app.logger.info(
                    f"Lien de paiement Lygos obtenu avec succès: {payment_link}"
                )
                return {
                    "statut": True,
                    "url": payment_link,
                    "token": order_id,
                    "message": "Lien de paiement Lygos généré",
                    "provider": "lygos",
                }
            else:
                error_message = response_data.get(
                    "message", "L'API Lygos n'a pas retourné de lien de paiement."
                )
                current_app.logger.error(
                    f"Erreur API Lygos (lien manquant): {error_message}"
                )
                return {"statut": False, "message": error_message}

        except requests.exceptions.HTTPError as http_err:
            current_app.logger.error(f"Erreur HTTP Lygos: {http_err}")
            try:
                error_body = http_err.response.json()
                current_app.logger.error(
                    f"Corps de la réponse d'erreur Lygos: {json.dumps(error_body, indent=2)}"
                )
                api_message = error_body.get(
                    "message", "Erreur inconnue de l'API Lygos."
                )
                return {"statut": False, "message": api_message}
            except json.JSONDecodeError:
                current_app.logger.error(
                    f"Réponse d'erreur Lygos (non-JSON): {http_err.response.text}"
                )
                return {
                    "statut": False,
                    "message": "Erreur de communication avec le service de paiement Lygos.",
                }
        except requests.exceptions.RequestException as req_err:
            current_app.logger.error(f"Erreur de requête Lygos: {req_err}")
            return {
                "statut": False,
                "message": "Impossible de contacter le service de paiement Lygos. Vérifiez votre connexion ou réessayez.",
            }
        except Exception as e:
            current_app.logger.error(f"Erreur inattendue (Lygos): {e}")
            return {
                "statut": False,
                "message": "Une erreur interne est survenue (Lygos).",
            }

    def get_payment(self, token):
        """
        Retrieves payment information using the token via Lygos API.
        """
        try:
            headers = {"api-key": self.api_key, "Content-Type": "application/json"}

            url = f"{self.get_payin_status_url}{token}"

            current_app.logger.info(f"Vérification du statut de paiement Lygos: {url}")

            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            payment_info = response.json()

            current_app.logger.info(
                f"Statut du paiement Lygos: {json.dumps(payment_info, indent=2)}"
            )

            return payment_info
        except Exception as e:
            current_app.logger.error(
                f"Erreur lors de la récupération du paiement Lygos: {str(e)}"
            )
            raise

    def check_deposit_status(self, token):
        """
        Alias for get_payment to have a more explicit name for checking status.
        """
        return self.get_payment(token)

    def request_withdrawal(self, amount, phone, country_code, withdraw_mode):
        """
        Requests a withdrawal (payout) via Lygos API.
        Note: Lygos may not support direct payouts. This is a placeholder implementation.
        """
        # Since Lygos appears to be primarily a payment gateway for receiving payments,
        # withdrawals might need to be handled manually or through another service.
        # For now, we'll return a manual withdrawal response.

        current_app.logger.info(
            f"Demande de retrait Lygos: amount={amount}, phone={phone}, country={country_code}, mode={withdraw_mode}"
        )

        # Placeholder for manual withdrawal process
        return {
            "status": "PENDING",
            "message": "Retrait initié - traitement manuel requis",
            "transaction_id": f"LYGOS_W_{int(time.time())}",
            "amount": amount,
            "phone": phone,
            "country_code": country_code,
            "withdraw_mode": withdraw_mode,
        }


def send_money(phone_number, amount, country_code, mode, **kwargs):
    """
    A wrapper function to send money using the LygosClient.
    """
    client = LygosClient()
    return client.request_withdrawal(
        amount=amount, phone=phone_number, country_code=country_code, withdraw_mode=mode
    )
