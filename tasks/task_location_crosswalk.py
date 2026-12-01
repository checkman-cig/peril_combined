"""Build reusable location crosswalk."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.spatial.build_location_crosswalk import STATES, YEAR, build_location_crosswalk
from src.config import LOCAL_DATA_ROOT


TIGER_DIR = LOCAL_DATA_ROOT / "raw" / "census" / f"tiger_{YEAR}"
CROSSWALK_PATH = (
    LOCAL_DATA_ROOT
    / "interim"
    / "crosswalks" / "location_crosswalk.csv"
)

TIGER_SHAPEFILES = {
    f"{state_abbr}_{kind}": (
        TIGER_DIR
        / state_abbr
        / f"tl_{YEAR}_{state_fips}_{kind}.shp"
    )
    for state_abbr, state_fips in STATES.items()
    for kind in ("tract", "place")
}

_CENSUS_GEOGRAPHY_DEPENDENCIES = {
    "policy_geocoded": LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv",
    "source_code": PROJECT_ROOT / "src" / "spatial" / "build_location_crosswalk.py",
    "tiger_shapefiles": TIGER_SHAPEFILES,
    "geography_constants": PROJECT_ROOT / "src" / "census" / "build_census_crosswalk.py",
}
_CENSUS_GEOGRAPHY_PRODUCTS = {
    "crosswalk": CROSSWALK_PATH,
}


def task_location_crosswalk(
    dependencies=_CENSUS_GEOGRAPHY_DEPENDENCIES,
    produces=_CENSUS_GEOGRAPHY_PRODUCTS,
) -> None:
    """Build the property geography crosswalk from prepared TIGER boundaries."""
    build_location_crosswalk(
        geocoded_path=dependencies["policy_geocoded"],
        tiger_dir=TIGER_DIR,
        output_path=produces["crosswalk"],
    )


