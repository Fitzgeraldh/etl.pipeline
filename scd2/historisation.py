"""Historisation des posts en SCD type 2.

Chaque version d'un post porte : version, date_debut_validite,
date_fin_validite (vide = version en cours) et is_current.
"""
from pathlib import Path

import pandas as pd

COLONNES_METIER = ["titre", "auteur", "texte", "categorie",
                   "nb_commentaires", "nb_reactions", "date_heure_post"]
COLONNES_VERSION = ["version", "date_debut_validite", "date_fin_validite", "is_current"]


def has_changed(nouveau: pd.Series, ancien: pd.Series) -> bool:
    """Vrai si au moins une colonne métier diffère (deux valeurs manquantes sont égales)."""
    for col in COLONNES_METIER:
        val_nouv = nouveau.get(col)
        val_anc = ancien.get(col)

        # Si les deux valeurs sont manquantes (NaN / None), on considère qu'il n'y a pas eu de changement
        if pd.isna(val_nouv) and pd.isna(val_anc):
            continue

        # Si une seule des deux est manquante, alors la colonne a bien changé
        if pd.isna(val_nouv) != pd.isna(val_anc):
            return True

        # Sinon on compare simplement les deux valeurs
        if val_nouv != val_anc:
            return True

    return False


def create_new_version(post: pd.Series, version: int, date_extraction: str) -> dict:
    """Construit le dictionnaire d'une nouvelle version active d'un post."""
    # On recopie l'id et toutes les colonnes métier du post
    ligne = {"id_post": post["id_post"]}
    for col in COLONNES_METIER:
        ligne[col] = post.get(col)

    # On ajoute les 4 colonnes techniques du SCD type 2 (date_fin vide = version toujours active)
    ligne["version"] = int(version)
    ligne["date_debut_validite"] = date_extraction
    ligne["date_fin_validite"] = None
    ligne["is_current"] = True
    return ligne


def close_version(historique: pd.DataFrame, index, date_fin: str) -> None:
    """Ferme une version active en fixant sa date de fin et en passant is_current à False."""
    historique.loc[index, "date_fin_validite"] = date_fin
    historique.loc[index, "is_current"] = False


def get_current_version(historique: pd.DataFrame, id_post: str):
    """Renvoie (index, ligne) de la version en cours, ou (None, None)."""
    if historique.empty:
        return None, None

    # On filtre sur le bon post et uniquement sur sa version courante
    masque = (historique["id_post"] == id_post) & (historique["is_current"] == True)  # noqa: E712
    en_cours = historique[masque]

    if en_cours.empty:
        return None, None

    # Normalement il n'y a qu'une seule version active par post : on renvoie son index et sa ligne
    idx = en_cours.index[0]
    return idx, historique.loc[idx]


def historiser_batch(nouveaux: pd.DataFrame, historique: pd.DataFrame, date_extraction: str) -> pd.DataFrame:
    """Intègre une extraction :
    - post inconnu           -> version 1
    - post inchangé          -> rien
    - post modifié           -> fermer la version courante, créer la suivante
    Un post absent n'est PAS fermé : il peut réapparaître."""
    hist = historique.copy()
    ajouts = []

    for _, post in nouveaux.iterrows():
        idx, version_actuelle = get_current_version(hist, post["id_post"])

        if version_actuelle is None:
            # Cas 1 : on ne connaît pas encore ce post -> on crée sa version 1
            ajouts.append(create_new_version(post, 1, date_extraction))
        elif has_changed(post, version_actuelle):
            # Cas 2 : au moins une colonne métier a bougé -> on ferme l'ancienne version et on ouvre la suivante
            close_version(hist, idx, date_extraction)
            nouvelle_version = int(version_actuelle["version"]) + 1
            ajouts.append(create_new_version(post, nouvelle_version, date_extraction))
        # Cas 3 : rien n'a changé -> on ne touche à rien

    # On ajoute toutes les nouvelles versions d'un coup à la fin du batch
    if ajouts:
        df_ajouts = pd.DataFrame(ajouts, columns=["id_post", *COLONNES_METIER, *COLONNES_VERSION])
        hist = df_ajouts if hist.empty else pd.concat([hist, df_ajouts], ignore_index=True)

    return hist


def etat_a_date(historique: pd.DataFrame, date: str) -> pd.DataFrame:
    """Photographie de la table telle qu'elle était à une date donnée."""
    if historique.empty:
        return historique.copy()

    # Une version est valide à 'date' si elle a déjà commencé (debut <= date)
    # et qu'elle n'est pas encore fermée à cette date (fin vide ou date < fin)
    debut_ok = historique["date_debut_validite"] <= date
    fin = historique["date_fin_validite"]
    fin_ok = fin.isna() | (fin == "") | (date < fin)

    return historique[debut_ok & fin_ok].reset_index(drop=True)


if __name__ == "__main__":
    hist = pd.DataFrame(columns=["id_post", *COLONNES_METIER, *COLONNES_VERSION])
    for dossier in sorted(Path("data_test").iterdir()):
        for fichier in dossier.glob("*.csv"):
            hist = historiser_batch(pd.read_csv(fichier, dtype={"id_post": str}), hist, dossier.name)

    hist["is_current"] = hist["is_current"].astype(bool)
    Path("output").mkdir(exist_ok=True)
    hist.to_csv("output/posts_historises.csv", index=False)

    # Vérifications automatiques sur le jeu de test SCD2
    assert len(hist) == 10, f"Attendu 10 versions, obtenu {len(hist)}"
    assert int(hist["is_current"].sum()) == 5, "Attendu 5 versions actives"

    print(f"Total de versions : {len(hist)}")
    print(f"Versions actives  : {int(hist['is_current'].sum())}")
    print("\nVersion max par post :")
    print(hist.groupby("id_post")["version"].max())

    # Contrôle sur post_3 (version 2 valide du 2020-01-02 au 2020-01-03)
    p3_v2 = hist[(hist["id_post"] == "post_3") & (hist["version"] == 2)].iloc[0]
    assert p3_v2["date_debut_validite"] == "2020-01-02"
    assert p3_v2["date_fin_validite"] == "2020-01-03"
    print(
        f"\npost_3 version 2 : valide du {p3_v2['date_debut_validite']} au {p3_v2['date_fin_validite']}"
    )

    # Exemple de requête temporelle (time-travel) avec etat_a_date()
    photo_02 = etat_a_date(hist, "2020-01-02")
    p3_le_02 = photo_02[photo_02["id_post"] == "post_3"].iloc[0]
    assert int(p3_le_02["nb_reactions"]) == 120
    print(
        f"Photographie au 2020-01-02 -> post_3 : {p3_le_02['nb_reactions']} réactions "
        f"et {p3_le_02['nb_commentaires']} commentaires."
    )
    print("\nTous les contrôles SCD Type 2 ont réussi.")
