"""Build property-level crime jurisdiction features."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.crime.build_crime_jurisdiction import build_crime_jurisdiction_features

_DEPENDENCIES = {
    "crosswalk": LOCAL_DATA_ROOT / "interim" / "crosswalks" / "location_crime_crosswalk.csv",
    "rates": LOCAL_DATA_ROOT / "raw" / "crime" / "crime_features_bundle" / "v1_crime_rates.parquet",
    "source_code": PROJECT_ROOT / "src" / "crime" / "build_crime_jurisdiction.py",
}
_PRODUCTS = {
    "policy_features": LOCAL_DATA_ROOT / "final" / "features" / "features_crime_jurisdiction.csv",
}


def task_feature_crime_jurisdiction(dependencies=_DEPENDENCIES, produces=_PRODUCTS) -> None:
    build_crime_jurisdiction_features(
        crosswalk_path=dependencies["crosswalk"],
        rates_path=dependencies["rates"],
        final_path=produces["policy_features"],
    )
