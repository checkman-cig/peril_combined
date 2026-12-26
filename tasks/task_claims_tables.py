"""Build local peril claims tables."""

from pathlib import Path
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT, PERIL_CONFIGS
from src.claims.common import CLASSIFIED_CLAIMS_RELATIVE_PATH


_DEPENDENCIES = {
    "runner": PROJECT_ROOT / "scripts" / "01_build_claims_tables.py",
    "common": PROJECT_ROOT / "src" / "claims" / "common.py",
    "classified_claims": LOCAL_DATA_ROOT / CLASSIFIED_CLAIMS_RELATIVE_PATH,
    "config": PROJECT_ROOT / "src" / "config.py",
}

_PRODUCTS = {
    peril: LOCAL_DATA_ROOT / "final" / f"claims_{peril}.csv"
    for peril in PERIL_CONFIGS
}


def task_claims_tables(
    dependencies=_DEPENDENCIES,
    produces=_PRODUCTS,
) -> None:
    """Build the local peril claims tables from the classified snapshot."""

    subprocess.run(
        [
            sys.executable,
            str(dependencies["runner"]),
            "--project-root",
            str(PROJECT_ROOT),
            "--local-data-root",
            str(LOCAL_DATA_ROOT),
            "--output-mode",
            "local",
        ],
        check=True,
    )
