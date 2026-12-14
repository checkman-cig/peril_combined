"""Join crime neighborhood predictors to properties."""
from pathlib import Path

import pandas as pd


def build_crime_neighborhood_features(crosswalk_path, rates_path, final_path):
    keys = ['policy_search_nbr', 'building_key']
    geo_key = 'v2_piece_id'
    cols = ['v2_larceny_index', 'v2_motor_vehicle_theft_index', 'v2_vandalism_index', 'v2_burglary_index']
    crosswalk = pd.read_csv(crosswalk_path, dtype={geo_key: "string"}, usecols=keys + [geo_key])
    rates = pd.read_parquet(rates_path, columns=[geo_key] + cols)
    rates[geo_key] = rates[geo_key].astype("string")
    assert not crosswalk.duplicated(keys).any()
    assert rates[geo_key].notna().all()
    features = crosswalk.merge(rates, on=geo_key, how="left", validate="many_to_one")[keys + cols]
    assert len(features) == len(crosswalk)
    assert not features.duplicated(keys).any()
    final_path = Path(final_path)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(final_path, index=False)
    print(f"Saved {len(features):,} policy rows to {final_path}")
    print(f"Properties with available predictors: {features[cols].notna().any(axis=1).sum():,}")
    return final_path
