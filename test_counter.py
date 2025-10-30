#!/usr/bin/env python3

import sys
import os

# Ajouter le répertoire parent au chemin
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Importer directement le compteur
from api.local_counter import local_counter

def main():
    print("Valeur actuelle du compteur:", local_counter.get_value())
    print("Test d'incrémentation:", local_counter.increment())

if __name__ == "__main__":
    main()
