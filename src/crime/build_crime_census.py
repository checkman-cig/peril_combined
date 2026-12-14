"""Join FBI county and place crime rates to properties."""
from pathlib import Path

import pandas as pd


def build_crime_census_features(
    crosswalk_path: str | Path,
    county_path: str | Path,
    place_path: str | Path,
    final_path: str | Path,
) -> Path:
    keys = ["policy_search_nbr", "building_key"]
    crosswalk = pd.read_csv(
        crosswalk_path,
        dtype={"county_fips": "string", "place_geoid": "string"},
        usecols=keys + ["county_fips", "place_geoid"],
    )
    county = pd.read_parquet(county_path)
    place = pd.read_parquet(place_path)
    county["county_geoid"] = county["county_geoid"].astype("string")
    place["place_geoid"] = place["place_geoid"].astype("string")
    county_cols = [c for c in county.columns if c.startswith("theft_")]
    place_cols = [c for c in place.columns if c.startswith("theft_")]
    assert len(county_cols) == len(place_cols) == 14
    assert not crosswalk.duplicated(keys).any()
    assert county["county_geoid"].notna().all()
    assert place["place_geoid"].notna().all()

    features = crosswalk.merge(
        county[["county_geoid"] + county_cols],
        left_on="county_fips", right_on="county_geoid",
        how="left", validate="many_to_one",
    ).merge(
        place[["place_geoid"] + place_cols],
        on="place_geoid", how="left", validate="many_to_one",
    )
    features = features[keys + county_cols + place_cols]
    assert len(features) == len(crosswalk)
    assert not features.duplicated(keys).any()
    final_path = Path(final_path)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(final_path, index=False)
    print(f"Saved {len(features):,} policy rows to {final_path}")
    print(f"County rates available: {features[county_cols].notna().any(axis=1).sum():,}")
    print(f"Place rates available: {features[place_cols].notna().any(axis=1).sum():,}")
    return final_path
