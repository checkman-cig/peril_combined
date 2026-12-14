"""Build the crime jurisdiction and neighborhood crosswalk."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.crime.build_crime_crosswalk import build_crime_crosswalk

_DEPENDENCIES = {
    "policy_geocoded": LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv",
    "gpkg": LOCAL_DATA_ROOT / "raw" / "crime" / "crime_features_bundle" / "crime_features.gpkg",
    "source_code": PROJECT_ROOT / "src" / "crime" / "build_crime_crosswalk.py",
}
_PRODUCTS = {"crosswalk": LOCAL_DATA_ROOT / "interim" / "crosswalks" / "location_crime_crosswalk.csv"}


def task_crime_crosswalk(dependencies=_DEPENDENCIES, produces=_PRODUCTS) -> None:
    build_crime_crosswalk(
        geocoded_path=dependencies["policy_geocoded"],
        gpkg_path=dependencies["gpkg"],
        output_path=produces["crosswalk"],
    )
