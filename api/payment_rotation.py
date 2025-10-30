# api/payment_rotation.py

import logging
import sys
from .lygos_client import LygosClient
from .local_counter import local_counter  # <-- Importez notre nouveau compteur local
from datetime import datetime
from typing import Dict, Any

# Le seuil est maintenant une constante ici
ROTATION_THRESHOLD = 1

# Configurer le logging pour afficher dans le terminal
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    stream=sys.stdout
)
logger = logging.getLogger(__name__)

class PaymentRotationManager:
    def __init__(self):
        self.lygos_client = LygosClient()
        
    def create_deposit(self, amount: float, user_id: int, user_phone: str,
                      transaction_id: int) -> Dict[str, Any]:
        """
        Crée un dépôt en utilisant toujours Lygos.
        """
        logger.info(f"PAIEMENT: Utilisation de LYGOS pour utilisateur {user_id}, montant {amount}.")

        # Appelle le client Lygos pour créer un paiement automatique
        result = self.lygos_client.create_payment(
            amount=amount,
            user_id=user_id,
            transaction_id=transaction_id
        )
        logger.info(f"Paiement LYGOS créé: {result.get('message', 'N/A')}")
        return result
    
    def get_provider_info(self) -> Dict[str, Any]:
        """
        Retourne les informations sur le fournisseur actuel (toujours Lygos).
        """
        return {
            'current_provider': 'LYGOS',
            'deposit_count': 0,  # Non utilisé
            'rotation_threshold': 1,  # Toujours Lygos
            'next_rotation_in': 0
        }
    
    def display_status(self):
        """
        Affiche le statut actuel (toujours Lygos).
        """
        info = self.get_provider_info()
        print("\n" + "="*50)
        print("STATUT DES PAIEMENTS")
        print("="*50)
        print(f"Fournisseur actuel: {info['current_provider']}")
        print("="*50 + "\n")
        logger.info(f"Statut affiché: Toujours LYGOS")

# Instance globale du gestionnaire de rotation
payment_manager = PaymentRotationManager()
next_rotation_in']}")
        print(f"Fournisseur actuel: {info['current_provider']}")
        print("="*50 + "\n")
        logger.info(f"Statut affiché: {info['deposit_count']}/{info['rotation_threshold']} - Prochain: {info['current_provider']}")

# Instance globale du gestionnaire de paiement (toujours Lygos)
payment_manager = PaymentRotationManager()
