"""Build Census geography and ACS features."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.census.build_census_crosswalk import YEAR
from src.census.build_census_join_features import build_census_property_features
from src.config import LOCAL_DATA_ROOT


CROSSWALK_PATH = LOCAL_DATA_ROOT / "interim" / "crosswalks" / "location_crosswalk.csv"

_CENSUS_JOIN_DEPENDENCIES = {
    "crosswalk": CROSSWALK_PATH,
    "tract_features": LOCAL_DATA_ROOT / "raw" / "census" / f"census_tract_features_{YEAR}.csv",
    "source_code": PROJECT_ROOT / "src" / "census" / "build_census_join_features.py",
}
_CENSUS_JOIN_PRODUCTS = {
    "policy_features": LOCAL_DATA_ROOT / "final" / "features" / "features_census.csv",
}


def task_census_join_features(
    dependencies=_CENSUS_JOIN_DEPENDENCIES,
    produces=_CENSUS_JOIN_PRODUCTS,
) -> None:
    """Join Census tract features to properties."""
    build_census_property_features(
        crosswalk_path=dependencies["crosswalk"],
        tract_features_path=dependencies["tract_features"],
        final_path=produces["policy_features"],
    )
