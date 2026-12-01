"""Build property-level PRISM features."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.spatial.prism import (
    PRISM_JAN_TMEAN_FEATURE,
    PRISM_JAN_TMEAN_OUTPUT,
)
from src.spatial.spatial_tools import build_spatial_features


PRISM_JAN_TMEAN_PATH = (
    LOCAL_DATA_ROOT
    / "raw"
    / "prism"
    / PRISM_JAN_TMEAN_OUTPUT
)
PRISM_FEATURE_PATH = (
    LOCAL_DATA_ROOT
    / "final"
    / "features"
    / "features_prism.csv"
)

_PRISM_DEPENDENCIES = {
    "policy_geocoded": LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv",
    "prism_january_tmean": PRISM_JAN_TMEAN_PATH,
    "prism_code": PROJECT_ROOT / "src" / "spatial" / "prism.py",
    "spatial_tools_code": (
        PROJECT_ROOT / "src" / "spatial" / "spatial_tools.py"
    ),
}


def task_feature_prism(
    dependencies=_PRISM_DEPENDENCIES,
    produces=PRISM_FEATURE_PATH,
) -> None:
    """Sample prepared PRISM raster and write one feature table."""
    sources = [
        {
            "type": "raster",
            "path": dependencies["prism_january_tmean"],
            "feature": PRISM_JAN_TMEAN_FEATURE,
            "band": 1,
        },
    ]

    build_spatial_features(
        geocoded_path=dependencies["policy_geocoded"],
        sources=sources,
        output_path=produces,
    )
