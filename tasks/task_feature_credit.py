"""Build property-level credit territory features."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.build_credit_features import build_credit_features

_DEPENDENCIES = {
    "crosswalk": LOCAL_DATA_ROOT / "interim" / "crosswalks" / "location_crosswalk.csv",
    "credit": LOCAL_DATA_ROOT / "raw" / "dustin_credit" / "Selected Credit Territories.xlsx",
    "source_code": PROJECT_ROOT / "src" / "build_credit_features.py",
    "geography_constants": PROJECT_ROOT / "src" / "census" / "build_census_crosswalk.py",
}
_PRODUCTS = {
    "policy_features": LOCAL_DATA_ROOT / "final" / "features" / "features_credit.csv",
}


def task_feature_credit(dependencies=_DEPENDENCIES, produces=_PRODUCTS) -> None:
    """Join credit territory assignments to policy-building keys."""
    build_credit_features(
        crosswalk_path=dependencies["crosswalk"],
        credit_path=dependencies["credit"],
        final_path=produces["policy_features"],
    )
