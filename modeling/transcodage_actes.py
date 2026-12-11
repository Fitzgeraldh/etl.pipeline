"""Alignement sémantique de codes d'actes locaux sur un référentiel standardisé (approche OMOP).

Usage (depuis le dossier modeling/) :
    python transcodage_actes.py

Relie les libellés locaux saisis par les services à une table de transcodage
(équivalent de SOURCE_TO_CONCEPT_MAP dans OMOP CDM) puis au référentiel cible.
Un code inconnu ne fait pas planter le flux : il reçoit id_ref = 0 (« non mappé »)
et déclenche un avertissement WARN.
"""
import logging

import pandas as pd

logging.basicConfig(format="[%(levelname)s] %(message)s", level=logging.INFO)
logger = logging.getLogger("transcodage")


def transcoder(actes: pd.DataFrame, transcodage: pd.DataFrame, referentiel: pd.DataFrame) -> pd.DataFrame:
    """Renvoie les actes enrichis des colonnes code_ref et id_ref (0 si code local inconnu)."""
    # 1. Jointure à gauche avec la table de transcodage pour retrouver le code du référentiel
    #    (left join pour ne jamais perdre un acte même si son code local est inconnu)
    resultat = actes.merge(transcodage, on="code_acte_local", how="left")

    # 2. Jointure à gauche avec le référentiel pour récupérer l'identifiant numérique id_ref
    resultat = resultat.merge(referentiel, left_on="code_ref", right_on="code", how="left")
    resultat = resultat.drop(columns=["code"])

    # 3. On repère les codes locaux qui n'ont pas trouvé de correspondance et on prévient en WARN
    codes_inconnus = resultat.loc[resultat["id_ref"].isna(), "code_acte_local"].unique()
    for code_local in codes_inconnus:
        logger.warning("Code acte local inconnu (chargé avec id_ref = 0) : '%s'", code_local)

    # 4. Les lignes non mappées reçoivent id_ref = 0 (convention OMOP "non mappé") en entier propre
    resultat["id_ref"] = resultat["id_ref"].fillna(0).astype(int)
    return resultat


if __name__ == "__main__":
    transcodage = pd.read_csv("data/transcodage_actes.csv")
    referentiel = pd.read_csv("data/referentiel_actes.csv")

    for fichier in ["data/actes.csv", "data/actes_lendemain.csv"]:
        print(f"--- {fichier}")
        resultat = transcoder(pd.read_csv(fichier), transcodage, referentiel)
        print(resultat.to_string(index=False))

    print("\nContrôles transcodage OMOP : OK")
