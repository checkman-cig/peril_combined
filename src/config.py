"""Project paths used by pytask."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_DATA_ROOT = Path(
    r"C:\Users\checkman\Documents\projects\peril_combined\data"
)


PERIL_FEATURES = {
    "fire": ["census", "prism", "tree"],
    "storm": ["census", "hrrr", "tree"],
    "theft": ["census", "crime_census", "crime_jurisdiction", "crime_neighborhood"],
}
