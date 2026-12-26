"""Project paths and shared peril configuration used by the pipeline."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_DATA_ROOT = Path(
    r"C:\Users\checkman\Documents\projects\peril_combined\data"
)


ACTIVE_MODEL_PERILS = [
    "fire",
    "storm",
    "theft",
    # "liability",
    # "mechanical_water",
    # "wildfire",
]


PERIL_CONFIGS = {
    "fire": {
        "peril_model_label": "Fire",
        "iso_perils_included": ["Fire"],
        "exclude_catastrophe": True,
        "spatial_features": ["census", "prism", "tree", "credit"],
    },
    "storm": {
        "peril_model_label": "Storm",
        "iso_perils_included": ["Non-Water Storm", "Water Weather"],
        "exclude_catastrophe": False,
        "spatial_features": ["census", "hrrr", "tree", "credit"],
    },
    "theft": {
        "peril_model_label": "Theft/Vandalism",
        "iso_perils_included": ["Theft/Vandalism"],
        "exclude_catastrophe": True,
        "spatial_features": [
            "census", "crime_census", "crime_jurisdiction", "crime_neighborhood", "credit"
        ],
    },
    "liability": {
        "peril_model_label": "Liability",
        "iso_perils_included": ["Liability"],
        "exclude_catastrophe": True,
        "spatial_features": ["credit"],
    },
    "mechanical_water": {
        "peril_model_label": "Mechanical/Water",
        "iso_perils_included": ["Breakdown", "Backup", "Leak/Burst", "Water NW"],
        "exclude_catastrophe": True,
        "spatial_features": ["credit"],
    },
    "wildfire": {
        "peril_model_label": "Wildfire",
        "iso_perils_included": ["Wildfire"],
        "exclude_catastrophe": False,
        "spatial_features": [],
    },
}


HISTORY_GROUPS = {
    "building_systems": ["fire", "mechanical_water"],
    "nonweather_property": ["fire", "mechanical_water", "theft"],
    "nonweather_claims": ["fire", "mechanical_water", "theft", "liability"],
    "external_hazard": ["storm", "wildfire"],
    "all_modeled_claims": list(PERIL_CONFIGS),
}


PERIL_FEATURES = {
    peril: PERIL_CONFIGS[peril]["spatial_features"]
    for peril in ACTIVE_MODEL_PERILS
}
