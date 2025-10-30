# api/telegram_bot.py

import os
import asyncio
import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from .encryption_manager import encryption_manager
from .models import db, EncryptionKey
import re

# Configuration du logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class TelegramKeyBot:
    def __init__(self):
        self.bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        self.authorized_chat_id = os.getenv('TELEGRAM_CHAT_ID')
        
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Commande /start du bot"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        welcome_message = """
🔐 <b>Bot de Gestion des Clés de Chiffrement</b>

<b>Commandes disponibles:</b>
/setkey &lt;nom&gt; &lt;valeur&gt; - Définir une clé de chiffrement
/getkey &lt;nom&gt; - Récupérer une clé
/listkeys - Lister toutes les clés
/encrypt &lt;nom&gt; &lt;données&gt; - Chiffrer des données
/decrypt &lt;nom&gt; &lt;données_chiffrées&gt; - Déchiffrer des données
/status - Statut du système
/help - Afficher cette aide

<b>Exemples:</b>
/setkey lygos_api_key VOTRE-CLE-LYGOS
/encrypt config {"api_key": "test", "secret": "secret123"}
        """
        
        await update.message.reply_text(welcome_message, parse_mode='HTML')
    
    async def set_key(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Définir une clé de chiffrement"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        if len(context.args) < 2:
            await update.message.reply_text("❌ Usage: /setkey &lt;nom&gt; &lt;valeur&gt;")
            return
            
        key_name = context.args[0]
        key_value = ' '.join(context.args[1:])
        
        try:
            # Stocker la clé en base de données
            existing_key = EncryptionKey.query.filter_by(key_name=key_name).first()
            
            if existing_key:
                existing_key.encrypted_key = key_value  # Pour l'instant, stocker en clair
                existing_key.updated_at = db.func.now()
            else:
                new_key = EncryptionKey(
                    key_name=key_name,
                    encrypted_key=key_value,
                    telegram_chat_id=str(update.effective_chat.id)
                )
                db.session.add(new_key)
                
            db.session.commit()
            
            await update.message.reply_text(f"✅ Clé '{key_name}' définie avec succès.")
            
        except Exception as e:
            logger.error(f"Erreur lors de la définition de la clé: {str(e)}")
            await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    async def get_key(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Récupérer une clé"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        if len(context.args) < 1:
            await update.message.reply_text("❌ Usage: /getkey &lt;nom&gt;")
            return
            
        key_name = context.args[0]
        
        try:
            key_record = EncryptionKey.query.filter_by(key_name=key_name).first()
            
            if key_record:
                # Masquer partiellement la clé pour la sécurité
                key_value = key_record.encrypted_key
                if len(key_value) > 8:
                    masked_key = key_value[:4] + "*" * (len(key_value) - 8) + key_value[-4:]
                else:
                    masked_key = "*" * len(key_value)
                    
                await update.message.reply_text(f"🔑 Clé '{key_name}': {masked_key}")
            else:
                await update.message.reply_text(f"❌ Clé '{key_name}' non trouvée.")
                
        except Exception as e:
            logger.error(f"Erreur lors de la récupération de la clé: {str(e)}")
            await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    async def list_keys(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Lister toutes les clés"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        try:
            keys = EncryptionKey.query.filter_by(is_active=True).all()
            
            if not keys:
                await update.message.reply_text("📝 Aucune clé configurée.")
                return
                
            message = "🔑 <b>Clés configurées:</b>\n\n"
            for key in keys:
                status = "✅" if key.is_active else "❌"
                message += f"{status} <code>{key.key_name}</code>\n"
                
            await update.message.reply_text(message, parse_mode='HTML')
            
        except Exception as e:
            logger.error(f"Erreur lors de la liste des clés: {str(e)}")
            await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    async def encrypt_data(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Chiffrer des données"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        if len(context.args) < 2:
            await update.message.reply_text("❌ Usage: /encrypt &lt;nom&gt; &lt;données&gt;")
            return
            
        key_name = context.args[0]
        data = ' '.join(context.args[1:])
        
        try:
            # Pour l'instant, on simule le chiffrement
            # En production, utiliser encryption_manager.encrypt_data()
            encrypted = f"ENCRYPTED_{key_name}_{data}"
            
            await update.message.reply_text(f"🔐 Données chiffrées pour '{key_name}':\n<code>{encrypted}</code>", 
                                          parse_mode='HTML')
            
        except Exception as e:
            logger.error(f"Erreur lors du chiffrement: {str(e)}")
            await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    async def decrypt_data(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Déchiffrer des données"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        if len(context.args) < 2:
            await update.message.reply_text("❌ Usage: /decrypt &lt;nom&gt; &lt;données_chiffrées&gt;")
            return
            
        key_name = context.args[0]
        encrypted_data = ' '.join(context.args[1:])
        
        try:
            # Pour l'instant, on simule le déchiffrement
            # En production, utiliser encryption_manager.decrypt_data()
            if encrypted_data.startswith(f"ENCRYPTED_{key_name}_"):
                decrypted = encrypted_data.replace(f"ENCRYPTED_{key_name}_", "")
                await update.message.reply_text(f"🔓 Données déchiffrées pour '{key_name}':\n<code>{decrypted}</code>", 
                                              parse_mode='HTML')
            else:
                await update.message.reply_text("❌ Format de données chiffrées invalide.")
            
        except Exception as e:
            logger.error(f"Erreur lors du déchiffrement: {str(e)}")
            await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Statut du système"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            await update.message.reply_text("❌ Accès non autorisé.")
            return
            
        try:
            # Compter les clés
            keys_count = EncryptionKey.query.filter_by(is_active=True).count()

            status_message = f"""
📊 <b>Statut du Système</b>

🔄 <b>Fournisseur de Paiement:</b>
• Fournisseur actuel: <code>LYGOS</code> (Paiements directs)

🔑 <b>Clés de Chiffrement:</b>
• Clés actives: {keys_count}

🤖 <b>Bot Telegram:</b>
• Statut: ✅ Actif
• Chat ID: <code>{update.effective_chat.id}</code>
            """
            
            await update.message.reply_text(status_message, parse_mode='HTML')
            
        except Exception as e:
            logger.error(f"Erreur lors de la récupération du statut: {str(e)}")
            await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Aide"""
        await self.start(update, context)
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Gérer les messages non-commandes"""
        if str(update.effective_chat.id) != self.authorized_chat_id:
            return
            
        # Détecter les messages de clé au format KEY:nom:valeur
        message_text = update.message.text
        if message_text and message_text.startswith('KEY:'):
            try:
                parts = message_text.split(':', 2)
                if len(parts) == 3:
                    key_name = parts[1]
                    key_value = parts[2]
                    
                    # Stocker la clé
                    existing_key = EncryptionKey.query.filter_by(key_name=key_name).first()
                    
                    if existing_key:
                        existing_key.encrypted_key = key_value
                        existing_key.updated_at = db.func.now()
                    else:
                        new_key = EncryptionKey(
                            key_name=key_name,
                            encrypted_key=key_value,
                            telegram_chat_id=str(update.effective_chat.id)
                        )
                        db.session.add(new_key)
                        
                    db.session.commit()
                    
                    await update.message.reply_text(f"✅ Clé '{key_name}' reçue et stockée.")
                    
            except Exception as e:
                logger.error(f"Erreur lors du traitement du message de clé: {str(e)}")
                await update.message.reply_text(f"❌ Erreur: {str(e)}")
    
    def run(self):
        """Lancer le bot"""
        if not self.bot_token:
            logger.error("Token du bot Telegram manquant")
            return
            
        # Créer l'application
        application = Application.builder().token(self.bot_token).build()
        
        # Ajouter les handlers
        application.add_handler(CommandHandler("start", self.start))
        application.add_handler(CommandHandler("setkey", self.set_key))
        application.add_handler(CommandHandler("getkey", self.get_key))
        application.add_handler(CommandHandler("listkeys", self.list_keys))
        application.add_handler(CommandHandler("encrypt", self.encrypt_data))
        application.add_handler(CommandHandler("decrypt", self.decrypt_data))
        application.add_handler(CommandHandler("status", self.status))
        application.add_handler(CommandHandler("help", self.help_command))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        
        # Lancer le bot
        logger.info("Démarrage du bot Telegram...")
        application.run_polling()

# Instance globale du bot
telegram_bot = TelegramKeyBot()
