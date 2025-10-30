# api/encryption_manager.py

import os
import base64
import hashlib
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from .models import db, EncryptionKey
from typing import Dict, Any, Optional
import requests
import json

class EncryptionManager:
    def __init__(self):
        self.telegram_bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        self.telegram_chat_id = os.getenv('TELEGRAM_CHAT_ID')
        self.salt = os.getenv('ENCRYPTION_SALT', 'thenebs_salt_2024').encode()
        
    def _derive_key_from_telegram(self, password: str) -> bytes:
        """
        Dérive une clé de chiffrement à partir d'un mot de passe Telegram
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key
    
    def _get_telegram_key(self, key_name: str) -> Optional[str]:
        """
        Récupère une clé de chiffrement depuis Telegram
        """
        try:
            if not self.telegram_bot_token or not self.telegram_chat_id:
                print("Configuration Telegram manquante")
                return None
                
            # Récupérer les messages du bot Telegram
            url = f"https://api.telegram.org/bot{self.telegram_bot_token}/getUpdates"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('ok'):
                    messages = data.get('result', [])
                    
                    # Chercher le message contenant la clé
                    for message in reversed(messages):  # Commencer par les plus récents
                        msg = message.get('message', {})
                        if (msg.get('chat', {}).get('id') == int(self.telegram_chat_id) and
                            msg.get('text', '').startswith(f'KEY:{key_name}:')):
                            return msg.get('text').split(':', 2)[2]
                            
        except Exception as e:
            print(f"Erreur lors de la récupération de la clé Telegram: {str(e)}")
            
        return None
    
    def _store_encrypted_key(self, key_name: str, encrypted_key: str, telegram_chat_id: str = None):
        """
        Stocke une clé chiffrée en base de données
        """
        try:
            # Vérifier si la clé existe déjà
            existing_key = EncryptionKey.query.filter_by(key_name=key_name).first()
            
            if existing_key:
                existing_key.encrypted_key = encrypted_key
                existing_key.telegram_chat_id = telegram_chat_id or self.telegram_chat_id
                existing_key.updated_at = db.func.now()
            else:
                new_key = EncryptionKey(
                    key_name=key_name,
                    encrypted_key=encrypted_key,
                    telegram_chat_id=telegram_chat_id or self.telegram_chat_id
                )
                db.session.add(new_key)
                
            db.session.commit()
            
        except Exception as e:
            print(f"Erreur lors du stockage de la clé chiffrée: {str(e)}")
            db.session.rollback()
    
    def encrypt_data(self, data: str, key_name: str, telegram_password: str) -> Optional[str]:
        """
        Chiffre des données avec une clé dérivée de Telegram
        """
        try:
            # Dériver la clé à partir du mot de passe Telegram
            key = self._derive_key_from_telegram(telegram_password)
            fernet = Fernet(key)
            
            # Chiffrer les données
            encrypted_data = fernet.encrypt(data.encode())
            encrypted_b64 = base64.b64encode(encrypted_data).decode()
            
            # Stocker la clé chiffrée en base
            self._store_encrypted_key(key_name, encrypted_b64)
            
            return encrypted_b64
            
        except Exception as e:
            print(f"Erreur lors du chiffrement: {str(e)}")
            return None
    
    def decrypt_data(self, encrypted_data: str, key_name: str, telegram_password: str) -> Optional[str]:
        """
        Déchiffre des données avec une clé dérivée de Telegram
        """
        try:
            # Dériver la clé à partir du mot de passe Telegram
            key = self._derive_key_from_telegram(telegram_password)
            fernet = Fernet(key)
            
            # Déchiffrer les données
            encrypted_bytes = base64.b64decode(encrypted_data.encode())
            decrypted_data = fernet.decrypt(encrypted_bytes)
            
            return decrypted_data.decode()
            
        except Exception as e:
            print(f"Erreur lors du déchiffrement: {str(e)}")
            return None
    
    def encrypt_sensitive_config(self, config_data: Dict[str, Any], telegram_password: str) -> Dict[str, Any]:
        """
        Chiffre une configuration sensible
        """
        encrypted_config = {}
        
        for key, value in config_data.items():
            if isinstance(value, str) and value:  # Chiffrer seulement les chaînes non vides
                encrypted_value = self.encrypt_data(value, f"config_{key}", telegram_password)
                if encrypted_value:
                    encrypted_config[key] = encrypted_value
                else:
                    encrypted_config[key] = value  # Garder la valeur originale si le chiffrement échoue
            else:
                encrypted_config[key] = value
                
        return encrypted_config
    
    def decrypt_sensitive_config(self, encrypted_config: Dict[str, Any], telegram_password: str) -> Dict[str, Any]:
        """
        Déchiffre une configuration sensible
        """
        decrypted_config = {}
        
        for key, value in encrypted_config.items():
            if isinstance(value, str) and value.startswith('gAAAAAB'):  # Vérifier si c'est du Fernet
                decrypted_value = self.decrypt_data(value, f"config_{key}", telegram_password)
                if decrypted_value:
                    decrypted_config[key] = decrypted_value
                else:
                    decrypted_config[key] = value  # Garder la valeur chiffrée si le déchiffrement échoue
            else:
                decrypted_config[key] = value
                
        return decrypted_config
    
    def send_telegram_notification(self, message: str) -> bool:
        """
        Envoie une notification Telegram
        """
        try:
            if not self.telegram_bot_token or not self.telegram_chat_id:
                return False
                
            url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"
            payload = {
                'chat_id': self.telegram_chat_id,
                'text': message,
                'parse_mode': 'HTML'
            }
            
            response = requests.post(url, json=payload, timeout=10)
            return response.status_code == 200
            
        except Exception as e:
            print(f"Erreur lors de l'envoi de notification Telegram: {str(e)}")
            return False
    
    def setup_telegram_key(self, key_name: str, key_value: str) -> bool:
        """
        Configure une clé via Telegram (pour l'administrateur)
        """
        try:
            if not self.telegram_bot_token or not self.telegram_chat_id:
                return False
                
            # Envoyer la clé via Telegram
            message = f"KEY:{key_name}:{key_value}"
            return self.send_telegram_notification(message)
            
        except Exception as e:
            print(f"Erreur lors de la configuration de la clé Telegram: {str(e)}")
            return False

# Instance globale du gestionnaire de chiffrement
encryption_manager = EncryptionManager()
