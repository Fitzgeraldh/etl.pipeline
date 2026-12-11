"""Journalisation du pipeline.

Format attendu d'une ligne :
    [2026-12-10 14:42:07] [INFO] Début de l'ETL pour 2026-01-06
Chaque ligne est AJOUTÉE au fichier log_path ET affichée en console.
"""
import logging
from pathlib import Path

logging.addLevelName(logging.WARNING, "WARN")  # On affiche WARN plutôt que WARNING pour des logs plus compacts

FORMAT = "[%(asctime)s] [%(levelname)s] %(message)s"
DATEFMT = "%Y-%m-%d %H:%M:%S"


def get_logger(log_path: str, level: int = logging.INFO) -> logging.Logger:
    """Renvoie un logger qui écrit dans log_path (mode ajout) et dans la console.

    Utilisation : logger.info(...), logger.warning(...), logger.error(...)
    """
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"etl.{Path(log_path).resolve()}")
    logger.setLevel(level)
    logger.propagate = False

    # On vérifie qu'il n'y a pas déjà de handlers, sinon chaque log sortirait en double
    if not logger.handlers:
        formatter = logging.Formatter(FORMAT, DATEFMT)

        # Sortie dans le fichier de log (en mode ajout pour ne jamais écraser l'historique)
        file_handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
        file_handler.setFormatter(formatter)

        # Sortie en parallèle dans le terminal pour suivre ce qui se passe en direct
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)

    return logger
