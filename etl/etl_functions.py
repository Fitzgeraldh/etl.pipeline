"""Fonctions d'extraction, de transformation et de chargement.

Une fonction = un rôle. Chacune se teste seule dans une console Python.
"""
import re
from pathlib import Path

import pandas as pd

COLONNES_OBLIGATOIRES = {"id_post", "date_heure_post"}
COLONNES_ENTIERES = ["nb_commentaires", "nb_reactions"]


def nom_forum(fichier: Path) -> str:
    """'ADHD_2026-01-06.csv' -> 'ADHD' ; 'forum1.csv' -> 'forum1'."""
    # On retire juste la date '_YYYY-MM-DD' à la fin du nom s'il y en a une
    return re.sub(r"_\d{4}-\d{2}-\d{2}$", "", fichier.stem)


def _colonnes_normalisees(df: pd.DataFrame) -> set[str]:
    """Renvoie l'ensemble des noms de colonnes en minuscules et sans espaces."""
    return {str(col).strip().lower() for col in df.columns}


def _lire_csv_forum(fichier: Path, logger) -> pd.DataFrame | None:
    """Lit un fichier CSV de forum en gérant un éventuel séparateur ';'.

    Renvoie None (avec un WARN) si le fichier est illisible ou incomplet.
    """
    # On lit d'abord avec le séparateur classique ',' en forçant id_post en texte
    try:
        df = pd.read_csv(fichier, dtype={"id_post": str})
    except Exception as exc:
        logger.warning("Fichier illisible ignoré : %s (%s)", fichier.name, exc)
        return None

    # Si les colonnes obligatoires manquent, c'est peut-être un fichier séparé par ';'
    if not COLONNES_OBLIGATOIRES.issubset(_colonnes_normalisees(df)):
        try:
            df_point_virgule = pd.read_csv(fichier, sep=";", dtype={"id_post": str})
        except Exception as exc:
            logger.warning("Fichier illisible ignoré : %s (%s)", fichier.name, exc)
            return None

        # Si avec ';' on retrouve bien nos colonnes, on garde ce fichier mais on prévient en WARN
        if COLONNES_OBLIGATOIRES.issubset(_colonnes_normalisees(df_point_virgule)):
            logger.warning(
                "Séparateur ';' détecté pour %s : fichier relu automatiquement",
                fichier.name,
            )
            df = df_point_virgule
        else:
            # Sinon le fichier est vraiment incomplet : on l'ignore sans faire planter le reste
            logger.warning(
                "Fichier incomplet (colonnes obligatoires manquantes) ignoré : %s",
                fichier.name,
            )
            return None

    return df


def extract_data(dossier: Path, date_extraction: str, logger) -> tuple[pd.DataFrame, dict]:
    """Lit tous les CSV d'une extraction.

    Renvoie (données empilées avec les colonnes forum et date_extraction,
             {forum: nombre de lignes lues}).
    """
    # Si le dossier du jour n'existe pas du tout, on lève une erreur que etl() va attraper
    if not dossier.exists() or not dossier.is_dir():
        raise FileNotFoundError(f"Dossier d'extraction introuvable : {dossier}")

    # On récupère tous les CSV triés par ordre alphabétique pour un comportement reproductible
    fichiers = sorted(dossier.glob("*.csv"))
    if not fichiers:
        logger.warning("Aucun fichier CSV trouvé dans %s", dossier)
        return pd.DataFrame(), {}

    dataframes = []
    lignes_par_forum: dict[str, int] = {}

    for fichier in fichiers:
        df = _lire_csv_forum(fichier, logger)
        if df is None:
            continue

        # On ajoute les infos manquantes dans le CSV : le nom du forum et la date du jour
        forum = nom_forum(fichier)
        df["forum"] = forum
        df["date_extraction"] = date_extraction
        lignes_par_forum[forum] = lignes_par_forum.get(forum, 0) + len(df)
        dataframes.append(df)

    if not dataframes:
        return pd.DataFrame(), lignes_par_forum

    # On empile tous les forums du jour dans un seul DataFrame
    return pd.concat(dataframes, ignore_index=True), lignes_par_forum


def transform_data(df: pd.DataFrame) -> pd.DataFrame:
    """Nettoie une extraction :
    1. noms de colonnes en minuscules, sans espace
    2. date_heure_post en date-heure (pd.to_datetime, errors="coerce")
    3. suppression des lignes sans id_post ou sans date
    4. compteurs en entiers (pd.to_numeric(...).astype("Int64"))
    5. dédoublonnage sur id_post en gardant l'extraction la plus récente
    """
    if df.empty:
        return df.copy()

    df_propre = df.copy()

    # 1. On met tous les noms de colonnes propres (minuscules, sans espaces autour)
    df_propre.columns = df_propre.columns.str.strip().str.lower()

    # On nettoie id_post et on transforme les chaînes vides en vraies valeurs manquantes
    df_propre["id_post"] = df_propre["id_post"].astype("string").str.strip()
    df_propre.loc[df_propre["id_post"] == "", "id_post"] = pd.NA

    # 2. On convertit la date de publication (les dates invalides deviennent NaT)
    df_propre["date_heure_post"] = pd.to_datetime(
        df_propre["date_heure_post"], errors="coerce"
    )

    # 3. On vire les lignes qui n'ont ni identifiant ni date valide
    df_propre = df_propre.dropna(subset=["id_post", "date_heure_post"])

    # 4. On convertit les compteurs en entiers nullable (Int64 accepte les valeurs vides)
    for col in COLONNES_ENTIERES:
        if col in df_propre.columns:
            df_propre[col] = pd.to_numeric(df_propre[col], errors="coerce").astype("Int64")

    # 5. On enlève les doublons d'id_post en gardant la version la plus récente
    df_propre = (
        df_propre.sort_values("date_extraction")
        .drop_duplicates(subset=["id_post"], keep="last")
        .reset_index(drop=True)
    )
    return df_propre


def load_data(df: pd.DataFrame, fichier_sortie: Path) -> dict:
    """Fusionne avec posts_reddit.csv s'il existe, dédoublonne sur id_post, réécrit le fichier.

    Quand un id_post existe déjà, on conserve la version issue de l'extraction la plus récente
    (tri par date_extraction, keep="last") afin de garder les compteurs à jour.
    Renvoie {forum: nombre de posts NOUVEAUX}.
    """
    fichier_sortie.parent.mkdir(parents=True, exist_ok=True)
    if df.empty:
        return {}

    # Si la table cible existe déjà, on la relit pour comparer et fusionner sans perdre l'ancien
    if fichier_sortie.exists():
        existant = pd.read_csv(fichier_sortie, dtype={"id_post": str})
        ids_existants = set(existant["id_post"].dropna())
        # On repère les posts qu'on n'a encore jamais vus
        nouveaux = df[~df["id_post"].isin(ids_existants)]
        fusionne = pd.concat([existant, df], ignore_index=True)
    else:
        # Premier chargement : tout est nouveau
        nouveaux = df
        fusionne = df.copy()

    # On compte le nombre de nouveaux posts pour chaque forum présent (même ceux à 0)
    forums_presents = df["forum"].unique()
    comptage_nouveaux = nouveaux.groupby("forum").size().to_dict()
    nouveaux_par_forum = {
        forum: int(comptage_nouveaux.get(forum, 0)) for forum in forums_presents
    }

    # On uniformise les types avant de réécrire pour éviter les flottants du genre "12.0"
    fusionne["date_heure_post"] = pd.to_datetime(
        fusionne["date_heure_post"], errors="coerce"
    )
    for col in COLONNES_ENTIERES:
        if col in fusionne.columns:
            fusionne[col] = pd.to_numeric(fusionne[col], errors="coerce").astype("Int64")

    # On trie par date d'extraction et on garde la dernière version de chaque post (SCD type 1)
    fusionne = (
        fusionne.sort_values("date_extraction")
        .drop_duplicates(subset=["id_post"], keep="last")
        .reset_index(drop=True)
    )
    fusionne.to_csv(fichier_sortie, index=False)

    return nouveaux_par_forum
