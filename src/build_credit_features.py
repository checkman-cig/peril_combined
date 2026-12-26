"""Join 2010 Census block group credit territories to policy locations."""
from pathlib import Path

import pandas as pd

from src.census.build_census_crosswalk import STATES


def build_credit_features(
    crosswalk_path: str | Path,
    credit_path: str | Path,
    final_path: str | Path,
) -> Path:
    """Build one row of credit territory features per policy-building."""
    keys = ["policy_search_nbr", "building_key"]
    geoid = "block_group_geoid_2010"
    credit_cols = ["credit_territory_raw", "wf_territory"]

    crosswalk = pd.read_csv(
        crosswalk_path,
        dtype={geoid: "string"},
        usecols=keys + [geoid],
        low_memory=False,
    )
    credit = pd.read_excel(
        credit_path,
        usecols=["CENSUS_BLOCK_GROUP", "Credit Territory Raw", "WF Territory"],
        dtype={"CENSUS_BLOCK_GROUP": "string"},
    ).rename(columns={
        "Credit Territory Raw": "credit_territory_raw",
        "WF Territory": "wf_territory",
    })
    parts = credit["CENSUS_BLOCK_GROUP"].str.extract(
        r"^([A-Z]{2})(\d{1,3})-(\d{1,6})-(\d)$"
    )
    credit[geoid] = (
        parts[0].map(STATES)
        + parts[1].str.zfill(3)
        + parts[2].str.zfill(6)
        + parts[3]
    ).astype("string")
    if not credit[geoid].str.fullmatch(r"\d{12}", na=False).all():
        raise ValueError("Invalid credit Census block group identifier.")
    if crosswalk.duplicated(keys).any():
        raise ValueError("Duplicate policy-building keys in location crosswalk.")

    features = crosswalk.merge(
        credit[[geoid] + credit_cols],
        on=geoid,
        how="left",
        validate="many_to_one",
    )[keys + credit_cols]

    final_path = Path(final_path)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(final_path, index=False)
    print(f"Saved {len(features):,} policy rows to {final_path}")
    for col in credit_cols:
        print(f"{col} available: {features[col].notna().sum():,}")
    return final_path
