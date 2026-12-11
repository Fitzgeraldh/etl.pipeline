"""Rapport d'exécution HTML d'un run de l'ETL.

Usage :
    python rapport_etl.py --date-extraction 2026-01-10
    python rapport_etl.py --id-execution "2026-12-10 15:42:07.123"
"""
import argparse
import html
from pathlib import Path

import pandas as pd


def choisir_execution(chargement: pd.DataFrame, id_execution=None, date_extraction=None) -> pd.Series:
    """La ligne de chargement.csv demandée : par identifiant, sinon la dernière pour cette date."""
    if id_execution:
        # On cherche la ligne exacte correspondant à l'identifiant demandé
        selection = chargement[chargement["id_execution"] == id_execution]
        if selection.empty:
            raise ValueError(f"Aucune exécution trouvée avec l'id '{id_execution}'.")
        return selection.iloc[-1]

    # Sinon on filtre par date d'extraction et on prend l'exécution la plus récente (la dernière)
    selection = chargement[chargement["date_extraction"] == date_extraction]
    if selection.empty:
        raise ValueError(f"Aucune exécution trouvée pour la date '{date_extraction}'.")
    return selection.iloc[-1]


def compter_niveaux(log_path: Path, id_execution: str) -> dict:
    """Nombre de lignes [WARN] et [ERROR] écrites par CETTE exécution.

    Indice : la ligne « Début de l'ETL ... (exécution <id>) » ouvre le bloc de l'exécution,
    la ligne « Début de l'ETL » suivante le ferme.
    """
    compteurs = {"WARN": 0, "ERROR": 0}
    if not log_path.exists():
        return compteurs

    marqueur_debut = f"(exécution {id_execution})"
    dans_bloc = False

    # On parcourt le fichier log ligne par ligne pour isoler uniquement ce run
    with log_path.open("r", encoding="utf-8") as fichier:
        for ligne in fichier:
            if "Début de l'ETL" in ligne:
                if marqueur_debut in ligne:
                    # On vient de trouver le début de notre exécution
                    dans_bloc = True
                    continue
                if dans_bloc:
                    # Un autre run démarre : on a fini de lire notre bloc
                    break

            if dans_bloc:
                if "[WARN]" in ligne:
                    compteurs["WARN"] += 1
                elif "[ERROR]" in ligne:
                    compteurs["ERROR"] += 1

    return compteurs


def indicateurs(run: pd.Series, historique: pd.DataFrame, path_input: Path,
                path_output: Path, log_path: Path) -> pd.DataFrame:
    """Tableau (Indicateur, Valeur). Minimum : statut, durée, forums traités, lignes lues,
    lignes après transformation, lignes chargées, total cumulé de posts, nb WARN et ERROR,
    forums sans nouvelle ligne."""
    id_exec = run["id_execution"]
    date_ext = run["date_extraction"]

    # On récupère le détail par forum uniquement pour cette exécution
    hist_run = historique[historique["id_execution"] == id_exec]
    nb_forums = len(hist_run)
    forums_sans_ajout = hist_run.loc[hist_run["nb_lignes_chargees"] == 0, "forum"].tolist()
    texte_forums_vides = ", ".join(forums_sans_ajout) if forums_sans_ajout else "Aucun"

    # On compte les fichiers présents dans le dossier source (si le dossier existe)
    dossier_source = path_input / str(date_ext)
    nb_fichiers_source = len(list(dossier_source.glob("*.csv"))) if dossier_source.exists() else 0

    # On regarde combien de posts au total sont actuellement stockés dans posts_reddit.csv
    fichier_posts = path_output / "posts_reddit.csv"
    total_cumule = len(pd.read_csv(fichier_posts, dtype={"id_post": str})) if fichier_posts.exists() else 0

    # On compte les alertes et erreurs liées à cette exécution dans le fichier de log
    niveaux = compter_niveaux(log_path, id_exec)

    lignes = [
        ("Identifiant d'exécution", id_exec),
        ("Date d'extraction", date_ext),
        ("Statut", run["statut"]),
        ("Durée (secondes)", run["duree_secondes"]),
        ("Fichiers CSV dans le dossier source", nb_fichiers_source),
        ("Forums traités", nb_forums),
        ("Lignes lues", run["nb_lignes_lues"]),
        ("Lignes après transformation", run["nb_lignes_transformees"]),
        ("Lignes chargées (nouvelles)", run["nb_lignes_chargees"]),
        ("Total cumulé de posts (posts_reddit.csv)", total_cumule),
        ("Nombre de WARN", niveaux["WARN"]),
        ("Nombre d'ERROR", niveaux["ERROR"]),
        ("Forums sans nouvelle ligne", texte_forums_vides),
    ]
    return pd.DataFrame(lignes, columns=["Indicateur", "Valeur"])


def _generer_html(run: pd.Series, table: pd.DataFrame, hist_run: pd.DataFrame,
                  runs_meme_date: pd.DataFrame) -> str:
    """Construit une page HTML simple et lisible pour le rapport d'exécution."""
    date_ext = html.escape(str(run["date_extraction"]))
    id_exec = html.escape(str(run["id_execution"]))
    statut = str(run["statut"])
    est_succes = statut == "succès"
    couleur_badge = "#1e7e34" if est_succes else "#c82333"

    # Si l'exécution a échoué, on affiche le message d'erreur bien visible en haut
    message_err = str(run.get("message_erreur", "") or "")
    if message_err.lower() == "nan":
        message_err = ""
    bloc_erreur = (
        f'<div class="erreur"><strong>Message d\'erreur :</strong> {html.escape(message_err)}</div>'
        if message_err
        else ""
    )

    # On ajoute le détail par forum si disponible
    bloc_forums = (
        hist_run[["forum", "nb_lignes_lues", "nb_lignes_chargees"]].to_html(index=False)
        if not hist_run.empty
        else "<p>Aucun forum traité lors de cette exécution.</p>"
    )

    # Bonus : tableau récapitulatif de toutes les exécutions lancées pour cette même date
    bloc_historique_date = runs_meme_date[
        ["id_execution", "date_debut", "duree_secondes", "statut", "nb_lignes_lues", "nb_lignes_chargees"]
    ].to_html(index=False)

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8">
  <title>Rapport ETL – {date_ext}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 2rem auto; max-width: 900px; color: #222; }}
    h1, h2 {{ color: #1b365d; }}
    .badge {{ display: inline-block; padding: 0.25rem 0.65rem; border-radius: 4px; color: #fff; font-weight: bold; background: {couleur_badge}; }}
    .erreur {{ background: #fdecea; border-left: 4px solid #c82333; padding: 0.75rem 1rem; margin: 1rem 0; }}
    table {{ border-collapse: collapse; width: 100%; margin: 1rem 0 2rem; }}
    th, td {{ border: 1px solid #d0d7de; padding: 0.5rem 0.75rem; text-align: left; }}
    th {{ background: #f3f6fa; }}
  </style>
</head>
<body>
  <h1>Rapport d'exécution ETL – {date_ext}</h1>
  <p><strong>Exécution :</strong> {id_exec} &nbsp;|&nbsp; <strong>Statut :</strong> <span class="badge">{html.escape(statut)}</span></p>
  {bloc_erreur}

  <h2>Indicateurs clés</h2>
  {table.to_html(index=False)}

  <h2>Détail par forum</h2>
  {bloc_forums}

  <h2>Historique des exécutions pour le {date_ext}</h2>
  {bloc_historique_date}
</body>
</html>
"""


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--id-execution")
    g.add_argument("--date-extraction")
    p.add_argument("--path-input", default="../data")
    p.add_argument("--path-output", default="../etl/output")
    p.add_argument("--log-path", default="../etl/log/etl.log")
    a = p.parse_args()

    out = Path(a.path_output)
    chargement = pd.read_csv(out / "chargement.csv", dtype=str)
    historique = pd.read_csv(out / "historique_chargement.csv", dtype={"id_execution": str})
    run = choisir_execution(chargement, a.id_execution, a.date_extraction)
    table = indicateurs(run, historique, Path(a.path_input), out, Path(a.log_path))

    # On isole le détail par forum et toutes les exécutions de cette date pour le HTML
    hist_run = historique[historique["id_execution"] == run["id_execution"]]
    runs_meme_date = chargement[chargement["date_extraction"] == run["date_extraction"]]

    # On écrit le fichier HTML dans le dossier courant (reporting/)
    fichier_rapport = Path(f"rapport_{run['date_extraction']}.html")
    fichier_rapport.write_text(
        _generer_html(run, table, hist_run, runs_meme_date),
        encoding="utf-8",
    )
    print(f"Rapport généré : {fichier_rapport.resolve()}")


if __name__ == "__main__":
    main()
