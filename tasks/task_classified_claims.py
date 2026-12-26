"""Extract and classify the shared local claims snapshot."""

from pathlib import Path
import os
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.claims.common import CLASSIFIED_CLAIMS_RELATIVE_PATH


_DEPENDENCIES = {
    "runner": PROJECT_ROOT / "scripts" / "01_build_classified_claims.py",
    "common": PROJECT_ROOT / "src" / "claims" / "common.py",
    "classification": PROJECT_ROOT / "src" / "claims" / "classification.py",
    "iso_replay": PROJECT_ROOT / "src" / "claims" / "_iso_replay.py",
}

_PRODUCTS = {
    "classified_claims": LOCAL_DATA_ROOT / CLASSIFIED_CLAIMS_RELATIVE_PATH,
}


def task_classified_claims(
    dependencies=_DEPENDENCIES,
    produces=_PRODUCTS,
) -> None:
    """Pull complete Oracle rows and run E5 once."""
    if not os.getenv("ORACLE_PASSWORD"):
        raise RuntimeError("ORACLE_PASSWORD is not set.")

    subprocess.run(
        [
            sys.executable,
            str(dependencies["runner"]),
            "--project-root",
            str(PROJECT_ROOT),
            "--local-data-root",
            str(LOCAL_DATA_ROOT),
        ],
        check=True,
    )
