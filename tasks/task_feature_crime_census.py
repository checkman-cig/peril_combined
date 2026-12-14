"""Build property-level FBI county and place crime features."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.crime.build_crime_census import build_crime_census_features

_FBI_ROOT = LOCAL_DATA_ROOT / "raw" / "crime" / "fbi"
_DEPENDENCIES = {
    "crosswalk": LOCAL_DATA_ROOT / "interim" / "crosswalks" / "location_crosswalk.csv",
    "county": _FBI_ROOT / "fbi_crime_county.parquet",
    "place": _FBI_ROOT / "fbi_crime_place.parquet",
    "source_code": PROJECT_ROOT / "src" / "crime" / "build_crime_census.py",
}
_PRODUCTS = {
    "policy_features": LOCAL_DATA_ROOT / "final" / "features" / "features_crime_census.csv",
}


def task_feature_crime_census(dependencies=_DEPENDENCIES, produces=_PRODUCTS) -> None:
    build_crime_census_features(
        crosswalk_path=dependencies["crosswalk"],
        county_path=dependencies["county"],
        place_path=dependencies["place"],
        final_path=produces["policy_features"],
    )
