"""Geocode policy_location addresses using the persistent Census cache."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import LOCAL_DATA_ROOT
from src import geocode_utils


def main():
    policy_path = LOCAL_DATA_ROOT / "final" / "policy_location.csv"
    progress_path = LOCAL_DATA_ROOT / "interim" / "geocode" / "geocode_batch_results.csv"
    output_path = LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv"

    policy = pd.read_csv(policy_path, low_memory=False)
    policy["address"] = policy["address"].astype("string").str.strip()
    addresses = geocode_utils.build_geocode_input(policy)
    cache = geocode_utils.load_saved_batch_geocodes(progress_path)

    if cache.empty:
        raise RuntimeError("Geocode cache is missing or empty. Run 00_seed_geocodes.py first.")
    if cache["input_address"].duplicated().any():
        raise ValueError("Duplicate addresses in geocode cache.")

    new_addresses = addresses.loc[
        ~addresses["input_address"].isin(cache["input_address"])
    ].copy()
    if not new_addresses.empty:
        new_addresses["matched_address"] = pd.NA
        new_addresses["x"] = pd.NA
        new_addresses["y"] = pd.NA
        new_addresses["qc_flag"] = "pending"
        cache = pd.concat([cache, new_addresses[cache.columns]], ignore_index=True)
        progress_path.parent.mkdir(parents=True, exist_ok=True)
        cache.to_csv(progress_path, index=False)

    outstanding = addresses.merge(
        cache[["input_address", "qc_flag"]],
        on="input_address",
        how="left",
        validate="one_to_one",
    )
    to_geocode = geocode_utils.prepare_current_input_rows(outstanding)
    print(f"Unique policy addresses: {len(addresses):,}")
    print(f"Addresses needing Census: {len(to_geocode):,}")
    cache = geocode_utils.geocode_batch_rows(
        to_geocode, batch_size=5000, output_path=progress_path, timeout=600
    )

    current = addresses.merge(cache, on="input_address", how="left", validate="one_to_one")
    if current["qc_flag"].isna().any() or current["qc_flag"].isin(["pending", "coordinate_conflict"]).any():
        raise RuntimeError("Geocoding is incomplete; final output was not written.")

    result = policy.merge(
        current[["input_address", "matched_address", "x", "y", "qc_flag"]],
        left_on="address",
        right_on="input_address",
        how="left",
        validate="many_to_one",
    )
    result = result.rename(columns={"x": "longitude", "y": "latitude"})
    result = result.drop(columns="input_address")
    if len(result) != len(policy):
        raise RuntimeError("Geocoding join changed the number of policy rows.")

    result = result[[
        "policy_search_nbr",
        "building_key",
        "location_number",
        "address",
        "matched_address",
        "longitude",
        "latitude",
        "qc_flag",
    ]]

    result.to_csv(output_path, index=False)
    print(f"Saved {len(result):,} policy locations: {output_path}")
    print(result["qc_flag"].value_counts(dropna=False).to_string())
    return result


if __name__ == "__main__":
    main()
