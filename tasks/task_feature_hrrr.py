"""Build property-level HRRR features."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.spatial.hrrr import HRRR_FEATURE_GRID_FILES, build_hrrr_spatial_features


HRRR_FEATURE_DIR = LOCAL_DATA_ROOT / "raw" / "hrrr"
HRRR_MAP_PATH = (
    LOCAL_DATA_ROOT
    / "interim"
    / "crosswalks"
    / "location_hrrr_grid_map.csv"
)
HRRR_FEATURE_PATH = LOCAL_DATA_ROOT / "final" / "features" / "features_hrrr.csv"

_HRRR_FEATURE_GRID_PATHS = {
    feature_file.replace(".nc", ""): HRRR_FEATURE_DIR / feature_file
    for feature_file in HRRR_FEATURE_GRID_FILES
}

_HRRR_DEPENDENCIES = {
    "spatial_tools_code": PROJECT_ROOT / "src" / "spatial" / "spatial_tools.py",
    "policy_geocoded": LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv",
    "hrrr_code": PROJECT_ROOT / "src" / "spatial" / "hrrr.py",
    **_HRRR_FEATURE_GRID_PATHS,
}


def task_feature_hrrr(
    dependencies=_HRRR_DEPENDENCIES,
    produces=HRRR_FEATURE_PATH,
) -> None:
    """Sample prepared HRRR grids and write the HRRR feature table."""
    feature_paths = [
        dependencies[feature_file.replace(".nc", "")]
        for feature_file in HRRR_FEATURE_GRID_FILES
    ]

    build_hrrr_spatial_features(
        geocoded_path=dependencies["policy_geocoded"],
        feature_paths=feature_paths,
        map_path=HRRR_MAP_PATH,
        output_path=produces,
    )
