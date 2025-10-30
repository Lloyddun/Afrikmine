#!/usr/bin/env python3
# api/monitor_payment_rotation.py

import sys
import os

# Ajouter le répertoire parent au chemin pour importer les modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.payment_rotation import payment_manager

def main():
    """
    Script pour surveiller l'avancement des tours de paiement avant Lygos dans le terminal.
    """
    try:
        payment_manager.display_status()
    except Exception as e:
        print(f"Erreur lors de l'affichage du statut: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
