"""Prepare external Census data. Run manually from the repository root."""

from pathlib import Path
import sys
import argparse
from urllib.request import urlretrieve
from zipfile import ZipFile

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.census.build_census_crosswalk import STATES, YEAR, prepare_tiger_tracts
from src.census.build_census_features import census_fetch_features


def prepare_tiger_places(tiger_dir: Path) -> None:
    for state_abbr, state_fips in STATES.items():
        state_dir = tiger_dir / state_abbr
        state_dir.mkdir(parents=True, exist_ok=True)
        filename = f"tl_{YEAR}_{state_fips}_place.zip"
        zip_path = state_dir / filename
        if not zip_path.exists():
            print(f"Downloading Census places for {state_abbr}...")
            urlretrieve(f"https://www2.census.gov/geo/tiger/TIGER{YEAR}/PLACE/{filename}", zip_path)
        if not (state_dir / filename.replace(".zip", ".shp")).exists():
            with ZipFile(zip_path) as archive:
                archive.extractall(state_dir)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--places-only", action="store_true")
    args = parser.parse_args()
    census_dir = LOCAL_DATA_ROOT / "raw" / "census"
    tiger_dir = census_dir / f"tiger_{YEAR}"

    prepare_tiger_places(tiger_dir)
    if args.places_only:
        return

    prepare_tiger_tracts(tiger_dir)
    census_fetch_features(
        tiger_dir=tiger_dir,
        raw_path=census_dir / f"acs_tract_raw_{YEAR}.csv",
        tract_features_path=census_dir / f"census_tract_features_{YEAR}.csv",
    )


if __name__ == "__main__":
    main()
