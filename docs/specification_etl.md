# Spécification technique – Pipeline ETL Santé (forums Reddit)

**Auteur :** Fitzgerald

## 1. Paramètres de la fonction `etl()`
| Paramètre | Rôle | Valeur par défaut |
|---|---|---|
| `date_extraction` | Date de l'extraction à traiter (format `YYYY-MM-DD`, correspond au sous-dossier d'entrée) | *(obligatoire)* |
| `path_input` | Dossier racine contenant les sous-dossiers d'extraction quotidiens | `"../data"` |
| `path_output` | Dossier de sortie contenant `posts_reddit.csv` et les tables de suivi (`chargement.csv`, `historique_chargement.csv`) | `"output"` |
| `log_path` | Chemin du fichier texte de journalisation (mode ajout) | `"log/etl.log"` |

## 2. Extraction (`extract_data`)
- **Fichiers lus :** tous les fichiers `*.csv` présents dans `<path_input>/<date_extraction>/` (parcourus via `Path.glob("*.csv")` triés par nom). `id_post` est systématiquement lu en chaîne de caractères (`dtype={"id_post": str}`).
- **Colonnes enrichies :**
  - `forum` : extrait du nom de fichier via `nom_forum()` (`ADHD_2026-01-06.csv` → `ADHD`, `forum1.csv` → `forum1`).
  - `date_extraction` : valeur du paramètre `date_extraction` (`YYYY-MM-DD`).
- **Gestion des anomalies :**
  - Dossier d'extraction absent → lève `FileNotFoundError`, interceptée par `etl()`, journalisée en **`ERROR`** et tracée avec `statut = "erreur"` dans `chargement.csv` sans faire planter l'appelant.
  - Dossier vide (aucun `*.csv`) → journalisé en **`WARN`**, renvoie un DataFrame vide et un dictionnaire vide.
  - Séparateur `;` au lieu de `,` → détecté et relu automatiquement avec `sep=";"` + message **`WARN`**.
  - Fichier illisible ou colonnes obligatoires manquantes (`id_post`, `date_heure_post`) → fichier ignoré en **`WARN`**, le traitement continue sur les fichiers suivants.

## 3. Transformation (`transform_data`)
| Règle | Objectif | Implémentation pandas |
|---|---|---|
| Normalisation des colonnes | Harmoniser les noms (minuscules, sans espaces superflus) | `df.columns = df.columns.str.strip().str.lower()` |
| Typage des dates et compteurs | Fiabiliser les calculs chronologiques et numériques tout en tolérant les valeurs manquantes | `pd.to_datetime(..., errors="coerce")` ; `pd.to_numeric(..., errors="coerce").astype("Int64")` |
| Filtrage qualité | Rejeter les lignes sans clé métier (`id_post` nul ou vide) ou sans date de publication valide | `df.dropna(subset=["id_post", "date_heure_post"])` |
| Dé-duplication intra-batch | Garantir l'unicité d'`id_post` au sein d'une même extraction | `df.sort_values("date_extraction").drop_duplicates(subset=["id_post"], keep="last")` |

## 4. Chargement incrémental & idempotence (`load_data`)
- **Table cible :** `<path_output>/posts_reddit.csv`.
- **Fusion avec l'existant :**
  - Premier chargement : création du fichier avec tous les posts transformés.
  - Chargements suivants : relecture de `posts_reddit.csv` (`dtype={"id_post": str}`), identification des `id_post` réellement nouveaux par forum, concaténation avec l'existant, tri par `date_extraction` et dédoublonnage sur `id_post` (`keep="last"`).
- **Stratégie de mise à jour (SCD Type 1) :** lorsqu'un `id_post` existe déjà, la version issue de l'extraction la plus récente est conservée afin de maintenir à jour les compteurs (`nb_commentaires`, `nb_reactions`). Un post absent d'une extraction ultérieure reste conservé dans la table afin de ne pas perdre les anciens posts sortis de la fenêtre glissante des 1 000 derniers posts.
- **Idempotence :** relancer une date déjà intégrée n'ajoute **0 nouvelle ligne**, ne crée aucun doublon et émet un **`WARN`** pour chaque forum sans nouveauté.

## 5. Journalisation & traçabilité
| Événement | Niveau | Format de message |
|---|---|---|
| Ouverture / clôture d'un run | `INFO` | `Début de l'ETL pour 2026-01-06 (exécution ...)` / `Fin de l'ETL pour 2026-01-06 : 2274 nouvelles lignes chargées` |
| Dossier d'extraction absent | `ERROR` | `Erreur lors de l'ETL pour 2026-01-11 : Dossier d'extraction introuvable : ../data/2026-01-11` |
| Fichier illisible / incomplet / séparateur `;` | `WARN` | `Séparateur ';' détecté pour forum1.csv : fichier relu automatiquement` |
| Forum sans nouveau post | `WARN` | `Aucune nouvelle ligne pour le forum stopbullying (2026-01-06)` |

Chaque exécution (succès ou erreur) est horodatée à la milliseconde (`id_execution`) et enregistrée en mode ajout dans :
- `output/chargement.csv` : métadonnées globales d'exécution (durée, statut, message d'erreur, volumes lus/transformés/chargés).
- `output/historique_chargement.csv` : granularité par forum (`nb_lignes_lues`, `nb_lignes_chargees`).

## 6. Jeu de test synthétique (`etl/data_test/`)
Quatre fichiers répartis sur 3 dates couvrant les principaux cas limites :
- `2020-01-01/forum1.csv` : 5 posts (`1` à `5`), séparateur `;` (vérifie la détection/correction automatique + `WARN`).
- `2020-01-02/forum1.csv` : 6 posts (`5` à `10`), chevauchement sur `id_post = 5` (5 nouveaux).
- `2020-01-03/forum1.csv` : 7 posts (`9` à `15`), chevauchement sur `9` et `10` (5 nouveaux).
- `2020-01-03/forum2.csv` : 7 posts (`20000` à `20006`), apparition d'un nouveau forum et `id_post` numériques (7 nouveaux).
- **Résultat attendu :** **22 posts uniques** (`15` sur `forum1`, `7` sur `forum2`), colonnes optionnelles (`texte`, `categorie`) absentes tolérées sans erreur.

## 7. Architecture des modules
| Fonction | Entrée | Sortie | Fichier |
|---|---|---|---|
| `etl()` | `date_extraction`, `path_input`, `path_output`, `log_path` | `dict` récapitulatif + écriture des données, logs et tables de suivi | `etl/etl_pipeline.py` |
| `nom_forum()` | `fichier: Path` | `str` (nom du forum) | `etl/etl_functions.py` |
| `extract_data()` | `dossier: Path`, `date_extraction: str`, `logger` | `tuple[pd.DataFrame, dict]` | `etl/etl_functions.py` |
| `transform_data()` | `df: pd.DataFrame` | `pd.DataFrame` nettoyé et dédoublonné | `etl/etl_functions.py` |
| `load_data()` | `df: pd.DataFrame`, `fichier_sortie: Path` | `dict` `{forum: nb_posts_nouveaux}` | `etl/etl_functions.py` |
| `get_logger()` | `log_path: str`, `level: int` | `logging.Logger` (`FileHandler` + `StreamHandler`) | `etl/log_functions.py` |
