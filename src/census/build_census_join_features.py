"""Join Census tract features to policy locations."""

from pathlib import Path

import pandas as pd

YEAR = 2024


PROJECT_ROOT = Path(__file__).resolve().parents[2]



def build_census_property_features(
    crosswalk_path: str | Path,
    tract_features_path: str | Path,
    final_path: str | Path,
) -> Path:
    """Join tract-level Census features to properties."""
    final_path = Path(final_path)
    final_path.parent.mkdir(parents=True, exist_ok=True)

    crosswalk = pd.read_csv(
        crosswalk_path,
        dtype={"tract_geoid": "string"},
        usecols=["policy_search_nbr", "building_key", "tract_geoid"],
    )
    tract_features = pd.read_csv(
        tract_features_path,
        dtype={"tract_geoid": "string"},
    )

    census_geo = crosswalk.merge(
        tract_features,
        on="tract_geoid",
        how="left",
    )
    census_geo.to_csv(final_path, index=False)

    matched_count = census_geo["housing_units"].notna().sum()
    print(f"Saved {len(census_geo):,} policy rows to {final_path}")
    print(f"Matched {matched_count:,} policy rows to ACS data")

    return final_path


def main() -> None:
    import sys
    sys.path.insert(0, str(PROJECT_ROOT))
    from src.config import LOCAL_DATA_ROOT

    build_census_property_features(
        crosswalk_path=(
            LOCAL_DATA_ROOT
            / "interim"
            / "crosswalks" / "location_crosswalk.csv"
        ),
        tract_features_path=(
            LOCAL_DATA_ROOT
            / "raw"
            / "census"
            / f"census_tract_features_{YEAR}.csv"
        ),
        final_path=(
            LOCAL_DATA_ROOT
            / "final"
            / "features"
            / "features_census.csv"
        ),
    )


if __name__ == "__main__":
    main()
