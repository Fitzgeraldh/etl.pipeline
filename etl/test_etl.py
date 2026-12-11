"""Suite de tests du pipeline ETL incrémental.

Usage (depuis le dossier etl/) :
    python test_etl.py
"""
import shutil
import sys
from pathlib import Path

import pandas as pd

from etl_pipeline import etl

# Nombre de posts uniques attendus sur le jeu de test synthétique (15 forum1 + 7 forum2)
NB_ATTENDU_TEST = 22


def lire_sortie(dossier: str) -> pd.DataFrame:
    """Relit posts_reddit.csv en forçant id_post en texte."""
    fichier = Path(dossier) / "posts_reddit.csv"
    if not fichier.exists():
        sys.exit(f"[ÉCHEC] {fichier} introuvable après exécution de etl().")
    return pd.read_csv(fichier, dtype={"id_post": str})


def tester_jeu_synthetique() -> None:
    """Vérifie le chargement incrémental, l'idempotence et la capture d'erreur sur data_test/."""
    shutil.rmtree("output_test", ignore_errors=True)
    Path("log/etl_test.log").unlink(missing_ok=True)

    for date_ext in ["2020-01-01", "2020-01-02", "2020-01-03"]:
        etl(date_ext, path_input="data_test", path_output="output_test", log_path="log/etl_test.log")

    res = lire_sortie("output_test")
    print(f"Jeu de test synthétique : {len(res)} posts uniques (attendu : {NB_ATTENDU_TEST})")
    assert not res["id_post"].duplicated().any(), "Doublons d'id_post détectés dans output_test/posts_reddit.csv"
    assert len(res) == NB_ATTENDU_TEST, f"Attendu {NB_ATTENDU_TEST} posts, obtenu {len(res)}"

    # Test d'idempotence sur une date déjà chargée
    relance = etl("2020-01-02", path_input="data_test", path_output="output_test", log_path="log/etl_test.log")
    assert relance["nouvelles_lignes"] == 0, "Relancer une date déjà chargée doit ajouter 0 ligne"

    # Test de capture d'erreur sur une date inexistante (ne doit pas planter)
    err = etl("2020-01-99", path_input="data_test", path_output="output_test", log_path="log/etl_test.log")
    assert err["statut"] == "erreur", "Une date absente doit retourner statut='erreur'"
    print("Tests synthétiques (incrémental, idempotence, erreur) : OK\n")


def tester_donnees_reelles() -> None:
    """Vérifie le chargement complet sur ../data/ si le jeu de données local est présent."""
    if not Path("../data/2026-01-03").is_dir():
        print("[INFO] Dossier ../data absent : tests sur données réelles ignorés.")
        return

    controle = {
        "2026-01-03": 188,
        "2026-01-04": 188,
        "2026-01-05": 3261,
        "2026-01-06": 5535,
        "2026-01-07": 6142,
        "2026-01-08": 6681,
        "2026-01-09": 7249,
        "2026-01-10": 7282,
    }
    shutil.rmtree("output", ignore_errors=True)
    Path("log/etl.log").unlink(missing_ok=True)

    for date_ext, attendu in controle.items():
        etl(date_ext)
        n = len(lire_sortie("output"))
        print(f"{date_ext} : {n} posts cumulés (attendu : {attendu})")
        assert n == attendu, f"Total cumulé inattendu pour {date_ext} : {n} != {attendu}"

    # Vérification de l'idempotence sur une date déjà intégrée
    relance = etl("2026-01-06")
    print(f"Relance du 2026-01-06 : {relance['nouvelles_lignes']} ligne(s) ajoutée(s) (attendu : 0)")
    assert relance["nouvelles_lignes"] == 0, "La relance d'une date déjà chargée doit ajouter 0 ligne"

    # Vérification de la traçabilité d'une erreur (dossier inexistant)
    err = etl("2026-01-11")
    print(f"Test date absente (2026-01-11) : statut = {err['statut']}")
    assert err["statut"] == "erreur", "Une date absente doit être tracée avec statut='erreur'"
    print("Tests sur données réelles : OK\n")


if __name__ == "__main__":
    tester_jeu_synthetique()
    tester_donnees_reelles()
    print("Tous les tests du pipeline ETL ont réussi.")
