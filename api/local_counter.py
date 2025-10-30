
# api/local_counter.py

import os
import threading
import logging
from flask import current_app

# Configurer un logger pour voir ce que fait le compteur
log = logging.getLogger(__name__)

class FileBasedCounter:
    """
    Un compteur robuste basé sur un fichier, conçu pour les environnements sans état (stateless).
    Il utilise un verrouillage pour la sécurité en cas de requêtes simultanées et des logs pour le débogage.
    """
    def __init__(self, filename='payment_counter.txt'):
        self._lock = threading.Lock()
        self._filename = filename
        self._path = None
        log.info("FileBasedCounter initialisé.")

    def _get_path(self):
        """
        Détermine et crée le chemin du fichier compteur de manière fiable.
        """
        if self._path is None:
            try:
                # Le dossier 'instance' est le meilleur endroit pour les données d'exécution.
                # S'il n'est pas persistant, on peut essayer le répertoire courant.
                instance_path = current_app.instance_path
                
                # S'assurer que le dossier existe
                if not os.path.exists(instance_path):
                    log.warning(f"Le dossier d'instance n'existe pas. Tentative de création à: {instance_path}")
                    os.makedirs(instance_path, exist_ok=True)
                
                self._path = os.path.join(instance_path, self._filename)
                log.info(f"Chemin du fichier compteur défini sur : {self._path}")
            except Exception as e:
                log.error(f"ERREUR CRITIQUE: Impossible de créer le chemin du dossier d'instance. {e}")
                # En dernier recours, utiliser le répertoire de travail
                self._path = os.path.abspath(self._filename)
                log.warning(f"Utilisation d'un chemin de secours : {self._path}")
        return self._path

    def _read_value(self):
        """Lit la valeur actuelle du compteur depuis le fichier."""
        path = self._get_path()
        try:
            with open(path, 'r') as f:
                value = int(f.read().strip())
                log.info(f"Lu la valeur {value} depuis {path}")
                return value
        except FileNotFoundError:
            log.warning(f"Fichier compteur non trouvé à {path}. On commence à 0.")
            return 0
        except (ValueError, TypeError):
            log.error(f"Le fichier compteur à {path} est corrompu. On le réinitialise à 0.")
            self._write_value(0) # Réinitialise si le contenu n'est pas un nombre
            return 0

    def _write_value(self, value):
        """Écrit une nouvelle valeur dans le fichier compteur."""
        path = self._get_path()
        try:
            with open(path, 'w') as f:
                f.write(str(value))
            log.info(f"Écrit la valeur {value} dans {path}")
        except Exception as e:
            log.error(f"Impossible d'écrire dans le fichier compteur à {path}. Erreur : {e}")

    def increment(self):
        """
        Incrémente le compteur de 1 de manière atomique et retourne la nouvelle valeur.
        C'est la fonction la plus importante.
        """
        with self._lock:  # Le verrou garantit qu'une seule requête à la fois peut modifier le fichier
            log.info("--- Début de l'incrémentation du compteur ---")
            current_value = self._read_value()
            new_value = current_value + 1
            self._write_value(new_value)
            log.info(f"Compteur incrémenté. Ancienne valeur: {current_value}, Nouvelle valeur: {new_value}")
            log.info("--- Fin de l'incrémentation ---")
            return new_value

    def reset(self):
        """Réinitialise le compteur à 0."""
        with self._lock:
            log.warning("Réinitialisation du compteur de rotation à 0.")
            self._write_value(0)

    def get_value(self):
        """Retourne la valeur actuelle sans l'incrémenter."""
        with self._lock:
            return self._read_value()

# Instance unique et globale du compteur pour toute l'application
local_counter = FileBasedCounter()