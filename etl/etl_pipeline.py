"""Pipeline ETL incrémental des forums Reddit : la fonction etl() orchestre les étapes."""
from datetime import datetime
from pathlib import Path

import pandas as pd

from etl_functions import extract_data, load_data, transform_data
from log_functions import get_logger


def _horodater_ms(instant: datetime) -> str:
    """Formate une date-heure à la milliseconde : '2026-12-10 15:42:07.123'."""
    return instant.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _enregistrer_chargement(fichier_chargement: Path, ligne_suivi: dict) -> None:
    """Ajoute une ligne récapitulative de l'exécution dans output/chargement.csv."""
    fichier_chargement.parent.mkdir(parents=True, exist_ok=True)
    df_suivi = pd.DataFrame([ligne_suivi])
    # On écrit l'en-tête seulement si le fichier n'existe pas encore, sinon on ajoute à la suite
    df_suivi.to_csv(
        fichier_chargement,
        mode="a",
        header=not fichier_chargement.exists(),
        index=False,
    )


def _enregistrer_historique(
    fichier_historique: Path,
    id_execution: str,
    date_extraction: str,
    lignes_lues_par_forum: dict,
    nouveaux_par_forum: dict,
) -> None:
    """Ajoute une ligne par forum traité dans output/historique_chargement.csv."""
    if not lignes_lues_par_forum:
        return

    fichier_historique.parent.mkdir(parents=True, exist_ok=True)
    # On prépare une ligne par forum avec ce qui a été lu et ce qui a vraiment été ajouté
    lignes = [
        {
            "id_execution": id_execution,
            "date_extraction": date_extraction,
            "forum": forum,
            "nb_lignes_lues": nb_lues,
            "nb_lignes_chargees": nouveaux_par_forum.get(forum, 0),
        }
        for forum, nb_lues in lignes_lues_par_forum.items()
    ]
    df_hist = pd.DataFrame(lignes)
    # Toujours en mode ajout pour ne jamais écraser l'historique des exécutions précédentes
    df_hist.to_csv(
        fichier_historique,
        mode="a",
        header=not fichier_historique.exists(),
        index=False,
    )


def etl(date_extraction: str, path_input: str = "../data", path_output: str = "output",
        log_path: str = "log/etl.log") -> dict:
    logger = get_logger(log_path)

    # On crée un identifiant unique horodaté à la milliseconde pour tracer cette exécution
    debut = datetime.now()
    id_execution = _horodater_ms(debut)

    # On initialise les compteurs et le statut avant le try pour que le finally ait tout sous la main
    statut = "succès"
    message_erreur = ""
    nb_lignes_lues = 0
    nb_lignes_transformees = 0
    nb_lignes_chargees = 0
    lignes_lues_par_forum: dict[str, int] = {}
    nouveaux_par_forum: dict[str, int] = {}

    dossier_sortie = Path(path_output)

    try:
        # 1. Log d'ouverture (avec l'id_execution pour pouvoir isoler ce run dans le rapport HTML)
        logger.info("Début de l'ETL pour %s (exécution %s)", date_extraction, id_execution)

        # 2. Extraction des CSV du dossier du jour
        dossier_extraction = Path(path_input) / date_extraction
        df_brut, lignes_lues_par_forum = extract_data(
            dossier_extraction, date_extraction, logger
        )
        nb_lignes_lues = len(df_brut)

        # 3. Nettoyage, typage et dédoublonnage de l'extraction
        df_propre = transform_data(df_brut)
        nb_lignes_transformees = len(df_propre)

        # 4. Fusion incrémentale avec posts_reddit.csv
        fichier_sortie = dossier_sortie / "posts_reddit.csv"
        nouveaux_par_forum = load_data(df_propre, fichier_sortie)
        nb_lignes_chargees = sum(nouveaux_par_forum.values())

        # 5. On prévient en WARN pour chaque forum qui n'a apporté aucun nouveau post
        for forum in lignes_lues_par_forum:
            if nouveaux_par_forum.get(forum, 0) == 0:
                logger.warning(
                    "Aucune nouvelle ligne pour le forum %s (%s)", forum, date_extraction
                )

        # 6. Log de clôture avec le bilan des ajouts
        logger.info(
            "Fin de l'ETL pour %s : %d nouvelles lignes chargées",
            date_extraction,
            nb_lignes_chargees,
        )

    except Exception as exc:
        # Si quelque chose plante (ex: dossier absent), on capture l'erreur sans crasher le script
        statut = "erreur"
        message_erreur = str(exc)
        logger.error("Erreur lors de l'ETL pour %s : %s", date_extraction, exc)

    finally:
        # Quoiqu'il arrive (succès ou erreur), on calcule la durée et on écrit dans les fichiers de suivi
        fin = datetime.now()
        duree_secondes = round((fin - debut).total_seconds(), 3)

        ligne_chargement = {
            "id_execution": id_execution,
            "date_extraction": date_extraction,
            "date_debut": _horodater_ms(debut),
            "date_fin": _horodater_ms(fin),
            "duree_secondes": duree_secondes,
            "statut": statut,
            "message_erreur": message_erreur,
            "nb_lignes_lues": nb_lignes_lues,
            "nb_lignes_transformees": nb_lignes_transformees,
            "nb_lignes_chargees": nb_lignes_chargees,
        }
        _enregistrer_chargement(dossier_sortie / "chargement.csv", ligne_chargement)
        _enregistrer_historique(
            dossier_sortie / "historique_chargement.csv",
            id_execution,
            date_extraction,
            lignes_lues_par_forum,
            nouveaux_par_forum,
        )

    return {
        "id_execution": id_execution,
        "statut": statut,
        "message_erreur": message_erreur,
        "nouvelles_lignes": nb_lignes_chargees,
        "lignes_lues_par_forum": lignes_lues_par_forum,
        "nouveaux_par_forum": nouveaux_par_forum,
    }
