# api/encryption.py

import os
import base64
import hashlib
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from .models import db, EncryptionKey
import requests
import json

class TelegramKeyManager:
    """Gestionnaire de clés utilisant Telegram comme stockage externe sécurisé"""
    
    def __init__(self, bot_token=None, admin_chat_id=None):
        self.bot_token = bot_token or os.environ.get('TELEGRAM_BOT_TOKEN')
        self.admin_chat_id = admin_chat_id or os.environ.get('TELEGRAM_ADMIN_CHAT_ID')
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        
    def send_encrypted_key(self, key_name, encrypted_data):
        """Envoie une clé chiffrée via Telegram"""
        if not self.bot_token or not self.admin_chat_id:
            raise ValueError("Token Telegram ou Chat ID manquant")
            
        message = f"🔐 NOUVELLE CLÉ CHIFFRÉE\n\nNom: {key_name}\nDonnées: {encrypted_data}\n\n⚠️ Stockez cette clé en sécurité"
        
        url = f"{self.base_url}/sendMessage"
        payload = {
            'chat_id': self.admin_chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            return True
        except Exception as e:
            print(f"Erreur envoi Telegram: {e}")
            return False
    
    def request_key_from_telegram(self, key_name):
        """Demande une clé via Telegram (pour déchiffrement)"""
        if not self.bot_token or not self.admin_chat_id:
            raise ValueError("Token Telegram ou Chat ID manquant")
            
        message = f"🔓 DEMANDE DE CLÉ\n\nNom: {key_name}\n\nVeuillez envoyer la clé de déchiffrement"
        
        url = f"{self.base_url}/sendMessage"
        payload = {
            'chat_id': self.admin_chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            return True
        except Exception as e:
            print(f"Erreur demande Telegram: {e}")
            return False

class AESEncryption:
    """Système de chiffrement AES avec gestion des clés via Telegram"""
    
    def __init__(self):
        self.telegram_manager = TelegramKeyManager()
        self.master_password = os.environ.get('MASTER_PASSWORD', 'default_master_key_change_me')
        
    def _derive_key(self, password, salt):
        """Dérive une clé à partir d'un mot de passe et d'un sel"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        return base64.urlsafe_b64encode(kdf.derive(password.encode()))
    
    def _generate_salt(self):
        """Génère un sel aléatoire"""
        return os.urandom(16)
    
    def encrypt_data(self, data, key_name="default"):
        """Chiffre des données et stocke la clé via Telegram"""
        try:
            # Générer un sel unique
            salt = self._generate_salt()
            
            # Dériver la clé à partir du mot de passe maître
            key = self._derive_key(self.master_password, salt)
            fernet = Fernet(key)
            
            # Chiffrer les données
            encrypted_data = fernet.encrypt(data.encode())
            
            # Préparer les données pour Telegram (sel + données chiffrées)
            telegram_data = {
                'salt': base64.b64encode(salt).decode(),
                'encrypted_data': base64.b64encode(encrypted_data).decode(),
                'key_name': key_name
            }
            
            # Envoyer via Telegram
            telegram_payload = json.dumps(telegram_data)
            self.telegram_manager.send_encrypted_key(key_name, telegram_payload)
            
            # Stocker en base de données (référence seulement)
            encrypted_key_record = EncryptionKey.query.filter_by(key_name=key_name).first()
            if not encrypted_key_record:
                encrypted_key_record = EncryptionKey(
                    key_name=key_name,
                    encrypted_key=telegram_payload,  # Stockage local de référence
                    telegram_chat_id=self.telegram_manager.admin_chat_id
                )
                db.session.add(encrypted_key_record)
            else:
                encrypted_key_record.encrypted_key = telegram_payload
                encrypted_key_record.updated_at = db.func.now()
            
            db.session.commit()
            
            return {
                'success': True,
                'key_name': key_name,
                'message': 'Données chiffrées et clé envoyée via Telegram'
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def decrypt_data(self, key_name="default", telegram_key_data=None):
        """Déchiffre des données en utilisant la clé de Telegram"""
        try:
            # Si pas de données Telegram fournies, récupérer depuis la base
            if not telegram_key_data:
                key_record = EncryptionKey.query.filter_by(key_name=key_name).first()
                if not key_record:
                    # Demander la clé via Telegram
                    self.telegram_manager.request_key_from_telegram(key_name)
                    return {
                        'success': False,
                        'message': 'Clé demandée via Telegram. Veuillez fournir les données de clé.'
                    }
                telegram_key_data = key_record.encrypted_key
            
            # Parser les données Telegram
            key_data = json.loads(telegram_key_data)
            salt = base64.b64decode(key_data['salt'])
            encrypted_data = base64.b64decode(key_data['encrypted_data'])
            
            # Dériver la clé
            key = self._derive_key(self.master_password, salt)
            fernet = Fernet(key)
            
            # Déchiffrer
            decrypted_data = fernet.decrypt(encrypted_data).decode()
            
            return {
                'success': True,
                'data': decrypted_data
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def encrypt_lygos_credentials(self, api_key, shop_name, message):
        """Chiffre spécifiquement les credentials Lygos"""
        credentials = {
            'api_key': api_key,
            'shop_name': shop_name,
            'message': message
        }
        return self.encrypt_data(json.dumps(credentials), 'lygos_credentials')
    
    def decrypt_lygos_credentials(self, telegram_key_data=None):
        """Déchiffre les credentials Lygos"""
        result = self.decrypt_data('lygos_credentials', telegram_key_data)
        if result['success']:
            result['credentials'] = json.loads(result['data'])
        return result

# Instance globale
aes_encryption = AESEncryption()
