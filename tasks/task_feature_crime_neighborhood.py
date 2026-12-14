"""Build property-level crime neighborhood features."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.crime.build_crime_neighborhood import build_crime_neighborhood_features

_DEPENDENCIES = {
    "crosswalk": LOCAL_DATA_ROOT / "interim" / "crosswalks" / "location_crime_crosswalk.csv",
    "rates": LOCAL_DATA_ROOT / "raw" / "crime" / "crime_features_bundle" / "v2_tract_index.parquet",
    "source_code": PROJECT_ROOT / "src" / "crime" / "build_crime_neighborhood.py",
}
_PRODUCTS = {
    "policy_features": LOCAL_DATA_ROOT / "final" / "features" / "features_crime_neighborhood.csv",
}


def task_feature_crime_neighborhood(dependencies=_DEPENDENCIES, produces=_PRODUCTS) -> None:
    build_crime_neighborhood_features(
        crosswalk_path=dependencies["crosswalk"],
        rates_path=dependencies["rates"],
        final_path=produces["policy_features"],
    )
