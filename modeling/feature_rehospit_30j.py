"""Feature engineering hospitalier : indicateur de réhospitalisation à 30 jours.

Usage (depuis le dossier modeling/) :
    python feature_rehospit_30j.py

Calcule, pour chaque séjour, une variable binaire `rehospit_30j` (couche analytique /
Feature Store) valant 1 si le même patient est réadmis dans les 30 jours suivant la sortie,
0 sinon.
"""
import pandas as pd


def rehospit_30j(sejours: pd.DataFrame) -> pd.DataFrame:
    """Renvoie les séjours enrichis d'une colonne rehospit_30j (0 ou 1)."""
    # On travaille sur une copie triée par patient puis par ordre chronologique d'admission
    df = sejours.copy().sort_values(["id_patient", "date_admission", "date_sortie"])

    # Pour chaque séjour, on va chercher la date d'admission du séjour suivant du même patient
    prochaine_admission = df.groupby("id_patient")["date_admission"].shift(-1)

    # On calcule le nombre de jours entre la sortie actuelle et la prochaine admission
    delai_jours = (prochaine_admission - df["date_sortie"]).dt.days

    # 1 si le patient revient entre 0 et 30 jours après sa sortie, 0 sinon (y compris s'il n'y a pas de séjour suivant)
    df["rehospit_30j"] = ((delai_jours >= 0) & (delai_jours <= 30)).astype(int)

    # On remet les lignes dans l'ordre d'origine du fichier
    return df.sort_index()


if __name__ == "__main__":
    sejours = pd.read_csv("data/sejours.csv", parse_dates=["date_admission", "date_sortie"], dayfirst=True)
    resultat = rehospit_30j(sejours)
    print(resultat.to_string(index=False))

    assert len(resultat) == len(sejours), "Il faut exactement une ligne par séjour"
    assert set(resultat["rehospit_30j"].unique()) <= {0, 1}, "rehospit_30j vaut 0 ou 1"
    print("\nContrôles feature réhospitalisation 30j : OK")
