"""Vérifie que l'environnement Python et les jeux de données du projet sont prêts.

Usage :
    python check_env.py
"""
import sys
from pathlib import Path

ok = True


def check(condition: bool, message: str, conseil: str = "") -> None:
    global ok
    statut = "[OK]  " if condition else "[KO]  "
    suite = "" if condition or not conseil else f"\n      -> {conseil}"
    print(f"{statut}{message}{suite}")
    ok = ok and condition


check(
    sys.version_info >= (3, 10),
    f"Python {sys.version.split()[0]} (3.10 minimum)",
    "installez Python 3.10 ou plus récent",
)

try:
    import pandas as pd

    version = tuple(int(x) for x in pd.__version__.split(".")[:2])
    check(version >= (2, 0), f"pandas {pd.__version__} (2.0 minimum)", "pip install -r requirements.txt")
except ImportError:
    check(False, "pandas absent", "pip install -r requirements.txt")

racine = Path(__file__).resolve().parent
check((racine / "etl" / "data_test").is_dir(), "jeu de test ETL (etl/data_test/) présent")
check((racine / "scd2" / "data_test").is_dir(), "jeu de test SCD2 (scd2/data_test/) présent")
check((racine / "modeling" / "data").is_dir(), "données de modélisation (modeling/data/) présentes")

# Le dossier data/ à la racine est optionnel (non versionné sur GitHub car volumineux)
dossier_data = racine / "data"
if dossier_data.is_dir():
    dates = sorted(p.name for p in dossier_data.iterdir() if p.is_dir())
    print(f"[INFO] {len(dates)} extraction(s) locale(s) détectée(s) dans data/")
else:
    print("[INFO] Dossier data/ absent (optionnel : les tests synthétiques fonctionnent sans)")

print(
    "\nEnvironnement prêt ! Lancez par exemple : cd etl && python test_etl.py"
    if ok
    else "\nCorrigez les points [KO] avant de lancer le pipeline."
)
sys.exit(0 if ok else 1)
