"""Geocode policy locations using the persistent Census address cache."""

from pathlib import Path
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT


_GEOCODE_DEPENDENCIES = {
    "policy_location": LOCAL_DATA_ROOT / "final" / "policy_location.csv",
    "runner": PROJECT_ROOT / "scripts" / "02_run_geocode.py",
    "geocode_utils": PROJECT_ROOT / "src" / "geocode_utils.py",
}

_GEOCODE_PRODUCT = LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv"


def task_geocode(
    dependencies=_GEOCODE_DEPENDENCIES,
    produces=_GEOCODE_PRODUCT,
) -> None:
    """Update geocoded policy locations; stop downstream tasks on failure."""
    subprocess.run(
        [sys.executable, str(dependencies["runner"])],
        check=True,
        cwd=PROJECT_ROOT,
    )
