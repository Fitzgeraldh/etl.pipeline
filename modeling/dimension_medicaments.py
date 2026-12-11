"""Alimentation incrémentale d'une table de dimension (médicaments).

Usage (depuis le dossier modeling/) :
    python dimension_medicaments.py

Ajoute les nouveaux médicaments issus d'un flux quotidien sans créer de doublon
et sans jamais modifier les clés de substitution (id_medicament) déjà utilisées
par les tables de faits.
"""
import pandas as pd


def inserer_nouveautes(dimension: pd.DataFrame, flux: pd.DataFrame) -> pd.DataFrame:
    """Renvoie la dimension complétée (colonnes id_medicament, intitule, code)."""
    # On garde seulement les colonnes utiles de la dimension et on enlève les doublons du flux
    flux_unique = flux[["intitule", "code"]].drop_duplicates(subset=["code"], keep="first")

    # On garde uniquement les médicaments dont le code n'existe pas encore dans la dimension
    codes_existants = set(dimension["code"])
    nouveaux = flux_unique[~flux_unique["code"].isin(codes_existants)].copy()

    # S'il n'y a aucune nouveauté, on renvoie la dimension telle quelle
    if nouveaux.empty:
        return dimension.copy()

    # On récupère le plus grand id déjà utilisé et on numérote les nouveaux juste à la suite
    id_max = int(dimension["id_medicament"].max()) if not dimension.empty else 0
    nouveaux["id_medicament"] = range(id_max + 1, id_max + 1 + len(nouveaux))

    # On remet les colonnes dans le même ordre que la dimension et on colle le tout ensemble
    nouveaux = nouveaux[["id_medicament", "intitule", "code"]]
    return pd.concat([dimension, nouveaux], ignore_index=True)


if __name__ == "__main__":
    dimension = pd.read_csv("data/medicament_dimension.csv")
    flux = pd.read_csv("data/medicament_flux.csv")
    resultat = inserer_nouveautes(dimension, flux)
    print(resultat.to_string(index=False))

    # Contrôles d'intégrité : aucun doublon de code et identifiants historiques préservés
    assert not resultat["code"].duplicated().any(), "Doublon de code dans la dimension"
    assert (
        resultat.merge(dimension, on=["id_medicament", "intitule", "code"]).shape[0]
        == len(dimension)
    ), "Un identifiant existant a changé"
    print("\nContrôles dimension médicaments : OK")
