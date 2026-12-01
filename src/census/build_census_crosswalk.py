"""Prepare Census tract boundaries."""

from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

YEAR = 2024
STATES = {
    "AZ": "04",
    "CA": "06",
    "NV": "32",
    "OR": "41",
    "WA": "53",
}
TIGER_BASE_URL = f"https://www2.census.gov/geo/tiger/TIGER{YEAR}/TRACT"


def prepare_tiger_tracts(tiger_dir: str | Path) -> None:
    """Download and extract Census tract boundaries if needed."""
    tiger_dir = Path(tiger_dir)
    tiger_dir.mkdir(parents=True, exist_ok=True)

    for state_abbr, state_fips in STATES.items():
        state_dir = tiger_dir / state_abbr
        state_dir.mkdir(parents=True, exist_ok=True)

        filename = f"tl_{YEAR}_{state_fips}_tract.zip"
        zip_path = state_dir / filename
        shapefile_path = state_dir / filename.replace(".zip", ".shp")

        if not zip_path.exists():
            print(f"Downloading Census tracts for {state_abbr}...")
            urlretrieve(f"{TIGER_BASE_URL}/{filename}", zip_path)

        if not shapefile_path.exists():
            with ZipFile(zip_path) as archive:
                archive.extractall(state_dir)
