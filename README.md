# Pipeline ETL Incrémental & Modélisation de Données de Santé

Pipeline ETL Python incrémental, idempotent et traçable conçu pour l'intégration quotidienne de données textuelles issues de forums de santé (Reddit), complété par un module d'historisation **SCD Type 2**, un générateur de **rapports d'exécution HTML** et trois modules de **modélisation d'entrepôt de données de santé** (dimension, alignement sémantique inspiré OMOP, feature engineering hospitalier).

**Auteur :** Fitzgerald  
**Stack :** Python 3.10+, pandas, logging, argparse

---

## Fonctionnalités clés

- **Pipeline ETL incrémental & idempotent (`etl/`)**
  - Ingestion multi-fichiers quotidienne avec gestion automatique des anomalies (détection et relecture des CSV séparés par `;` en `WARN`, fichiers corrompus/incomplets ignorés sans interrompre le flux, dossiers absents capturés en `ERROR`).
  - Nettoyage, typage strict (`id_post` en texte, `date_heure_post` en `datetime`, compteurs en `Int64` nullable) et dédoublonnage sur la clé métier (`keep="last"`).
  - Chargement incrémental sans perte d'historique et **idempotence garantie** (relancer une date déjà intégrée ajoute `0` ligne).
- **Observabilité & Reporting HTML (`etl/` + `reporting/`)**
  - Journalisation structurée (`INFO` / `WARN` / `ERROR`) en console et dans `etl/log/etl.log`.
  - Suivi persistent par exécution (`etl/output/chargement.csv`) et par forum (`etl/output/historique_chargement.csv`) via bloc `try / except / finally` horodaté à la milliseconde.
  - Génération de rapports d'exécution HTML autonome par date ou par identifiant d'exécution (`reporting/rapport_etl.py`).
- **Historisation SCD Type 2 (`scd2/`)**
  - Gestion de versions (`version`, `date_debut_validite`, `date_fin_validite`, `is_current`) avec tolérance aux valeurs manquantes et conservation des entités temporairement absentes.
  - Requête temporelle (*time-travel*) via `etat_a_date(historique, date)` pour reconstruire l'état exact des données à n'importe quelle date.
- **Modélisation Entrepôt / OMOP / Feature Store (`modeling/`)**
  - Alimentation incrémentale d'une dimension (`dimension_medicaments.py`) sans altération des clés de substitution existantes.
  - Alignement sémantique de codes locaux sur un référentiel (`transcodage_actes.py`, logique `SOURCE_TO_CONCEPT_MAP` d'OMOP avec `id_ref = 0` + `WARN` pour les codes non mappés).
  - Calcul de feature clinique (`feature_rehospit_30j.py`) : indicateur de réhospitalisation à 30 jours par séjour (`groupby` + `shift`).

---

## Architecture du projet

```text
.
├── check_env.py                  # Vérification de l'environnement Python & des données
├── requirements.txt              # Dépendances Python (pandas >= 2.0)
├── docs/
│   └── specification_etl.md      # Spécification technique complète du pipeline ETL
├── etl/                          # Pipeline ETL incrémental, logs et suite de tests
│   ├── log_functions.py          # Configuration du logger (fichier + console)
│   ├── etl_functions.py          # Extraction, transformation et chargement incrémental
│   ├── etl_pipeline.py           # Orchestration, gestion d'erreurs et tables de suivi
│   ├── test_etl.py               # Tests automatisés (synthétiques + données locales)
│   ├── data_test/                # Jeu de test synthétique autonome (4 CSV, 3 dates)
│   ├── log/etl.log               # Exemple de journal d'exécution
│   └── output/                   # Tables de suivi (chargement.csv, historique_chargement.csv)
├── reporting/                    # Générateur de rapports d'exécution HTML
│   ├── rapport_etl.py
│   ├── rapport_2026-01-10.html   # Exemple de rapport (exécution en succès)
│   └── rapport_2026-01-11.html   # Exemple de rapport (exécution en erreur capturée)
├── scd2/                         # Historisation en dimension à évolution lente (SCD Type 2)
│   ├── historisation.py
│   ├── data_test/
│   └── output/posts_historises.csv
└── modeling/                     # Cas pratiques de modélisation santé
    ├── dimension_medicaments.py
    ├── transcodage_actes.py
    ├── feature_rehospit_30j.py
    └── data/                     # Jeux de données de démonstration
```

---

## Démarrage rapide

### 1. Installation

```bash
python -m venv .venv
source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python check_env.py
```

### 2. Lancer les tests du pipeline ETL

Les tests synthétiques fonctionnent de manière autonome (sans nécessiter le jeu de données brut `data/`). Si le dossier `data/` est présent localement, la suite exécute également la validation complète sur les extractions quotidiennes.

```bash
cd etl
python test_etl.py
```

### 3. Générer un rapport d'exécution HTML

```bash
cd reporting
python rapport_etl.py --date-extraction 2026-01-10
# Ou sur une exécution en erreur :
python rapport_etl.py --date-extraction 2026-01-11
```

### 4. Exécuter le module d'historisation SCD Type 2

```bash
cd scd2
python historisation.py
```

### 5. Exécuter les modules de modélisation santé

```bash
cd modeling
python dimension_medicaments.py
python transcodage_actes.py
python feature_rehospit_30j.py
```

---

## Documentation

La spécification détaillée des règles d'extraction, de nettoyage, de dédoublonnage, de gestion d'anomalies et d'idempotence est disponible dans [docs/specification_etl.md](docs/specification_etl.md).
