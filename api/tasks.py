from flask_apscheduler import APScheduler
from flask import current_app
from .models import db, Transaction, User, TransactionStatus, TransactionType
# Removed MoneyFusion import - now using Lygos
from .cron import _process_daily_gains_internal, _process_pending_withdrawals_internal
import requests

# Initialisation du planificateur
scheduler = APScheduler()

def reinit_scheduler():
    """Réinitialise l'instance du planificateur."""
    global scheduler
    if scheduler.running:
        scheduler.shutdown()
    scheduler = APScheduler()

def verify_pending_deposits_job():
    """Vérifie les dépôts en attente"""
    try:
        with current_app.app_context():
            # Logique pour vérifier les dépôts en attente
            print("Vérification des dépôts en attente...")
    except Exception as e:
        print(f"Erreur lors de la vérification des dépôts: {e}")

def register_jobs(app):
    """Enregistre les tâches planifiées"""
    # Tâche quotidienne pour traiter les gains
    scheduler.add_job(
        func=process_daily_gains_job,
        trigger="interval",
        hours=24,
        id='process_daily_gains',
        name='Process Daily Investment Gains',
        replace_existing=True
    )

    # Tâche quotidienne pour traiter les retraits
    scheduler.add_job(
        func=process_pending_withdrawals_job,
        trigger="interval",
        hours=24,
        id='process_pending_withdrawals',
        name='Process Pending Withdrawals',
        replace_existing=True
    )

    # Tâche pour vérifier les dépôts en attente (toutes les heures)
    scheduler.add_job(
        func=verify_pending_deposits_job,
        trigger="interval",
        hours=1,
        id='verify_pending_deposits',
        name='Verify Pending Deposits',
        replace_existing=True
    )

    print("Tâches planifiées enregistrées avec succès")

def process_daily_gains_job():
    """Wrapper pour process_daily_gains avec contexte d'application"""
    try:
        with current_app.app_context():
            processed_count = _process_daily_gains_internal()
            print(f"Processed gains for {processed_count} investments.")
    except Exception as e:
        print(f"Erreur lors du traitement des gains quotidiens: {e}")
        raise

def process_pending_withdrawals_job():
    """Wrapper pour process_pending_withdrawals avec contexte d'application"""
    try:
        with current_app.app_context():
            processed_count, failed_count = _process_pending_withdrawals_internal()
            print(f"Processed {processed_count} withdrawals. {failed_count} failed.")
    except Exception as e:
        print(f"Erreur lors du traitement des retraits en attente: {e}")
        raise