"""Seed the address-level geocoding cache from historical policy geocodes."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import LOCAL_DATA_ROOT


policy_path = LOCAL_DATA_ROOT / "final" / "policy_location.csv"
history_path = LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv"
output_path = LOCAL_DATA_ROOT / "interim" / "geocode_batch_results.csv"

policy = pd.read_csv(policy_path, usecols=["address"])
history = pd.read_csv(
    history_path, usecols=["address", "latitude", "longitude"]
)

policy["address"] = policy["address"].astype("string").str.strip()
history["address"] = history["address"].astype("string").str.strip()

addresses = policy[["address"]].drop_duplicates().copy()
history["latitude"] = pd.to_numeric(history["latitude"], errors="coerce")
history["longitude"] = pd.to_numeric(history["longitude"], errors="coerce")

valid = (
    history["latitude"].between(-90, 90)
    & history["longitude"].between(-180, 180)
    & history["latitude"].ne(99.99)
    & history["longitude"].ne(99.99)
)
history = history.loc[valid, ["address", "latitude", "longitude"]].drop_duplicates()

counts = history.groupby("address", dropna=False).size()
unique_addresses = counts[counts == 1].index
reusable = history[history["address"].isin(unique_addresses)]

cache = addresses.merge(reusable, on="address", how="left", validate="one_to_one")
cache = cache.rename(
    columns={"address": "input_address", "longitude": "x", "latitude": "y"}
)
cache["matched_address"] = pd.NA
cache["qc_flag"] = "pending"
cache.loc[cache["x"].notna(), "qc_flag"] = "ok"
cache.loc[cache["input_address"].isin(counts[counts > 1].index), "qc_flag"] = "coordinate_conflict"
cache = cache[["input_address", "matched_address", "x", "y", "qc_flag"]]

output_path.parent.mkdir(parents=True, exist_ok=True)
cache.to_csv(output_path, index=False)

print(f"Unique policy addresses: {len(cache):,}")
print(cache["qc_flag"].value_counts().to_string())
print(f"Saved: {output_path}")
