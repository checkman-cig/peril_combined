"""Address-level Census geocoding utilities for peril_combined."""

from pathlib import Path
from io import StringIO
import csv
import tempfile

import pandas as pd
import requests


CACHE_COLS = ["input_address", "matched_address", "x", "y", "qc_flag"]


def build_geocode_input(df_policy: pd.DataFrame) -> pd.DataFrame:
    """Build one input row per distinct policy address."""
    return (
        df_policy[["address"]]
        .rename(columns={"address": "input_address"})
        .drop_duplicates()
        .reset_index(drop=True)
    )


def load_saved_batch_geocodes(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=CACHE_COLS)
    return pd.read_csv(path, usecols=CACHE_COLS, low_memory=False)


def prepare_current_input_rows(df_geocode: pd.DataFrame) -> pd.DataFrame:
    """Select addresses not yet attempted by Census."""
    return (
        df_geocode.loc[
            df_geocode["qc_flag"].isin(["pending", "coordinate_conflict"]),
            ["input_address"],
        ]
        .drop_duplicates()
        .reset_index(drop=True)
    )


def attach_geocodes(df_geocode: pd.DataFrame, new_geo_df: pd.DataFrame) -> pd.DataFrame:
    """Attach cached results by address, preserving policy row count."""
    return df_geocode.merge(
        new_geo_df[CACHE_COLS].drop_duplicates("input_address"),
        on="input_address",
        how="left",
        validate="many_to_one",
    )


def geocode_batch_rows(
    rows_df: pd.DataFrame,
    batch_size: int = 5000,
    output_path: str | Path | None = None,
    timeout: int = 600,
) -> pd.DataFrame:
    """Geocode outstanding addresses, saving the full cache after every batch."""
    existing = (
        load_saved_batch_geocodes(output_path)
        if output_path is not None
        else pd.DataFrame(columns=CACHE_COLS)
    )
    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    processed = existing.loc[
        ~existing["qc_flag"].isin(["pending", "coordinate_conflict"]),
        "input_address",
    ]
    rows_df = rows_df.loc[
        ~rows_df["input_address"].isin(processed), ["input_address"]
    ].drop_duplicates().reset_index(drop=True)

    results = []
    url = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"

    for start in range(0, len(rows_df), batch_size):
        batch = rows_df.iloc[start:start + batch_size].copy()
        batch["batch_id"] = batch.index.astype(str)
        upload_df = pd.DataFrame({
            "id": batch["batch_id"],
            "street": batch["input_address"],
            "city": "",
            "state": "",
            "zip": "",
        })
        print(f"Submitting Census batch rows {start:,} to {start + len(batch):,}")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as tmp:
            upload_df.to_csv(tmp, header=False, index=False)
            tmp_path = Path(tmp.name)
        try:
            with tmp_path.open("rb") as f:
                response = requests.post(
                    url,
                    files={"addressFile": f},
                    data={"benchmark": "Public_AR_Current"},
                    timeout=timeout,
                )
            response.raise_for_status()
        except requests.RequestException as e:
            raise RuntimeError("Census batch request failed; completed batches are saved.") from e
        finally:
            tmp_path.unlink(missing_ok=True)

        parsed = []
        for row in csv.reader(StringIO(response.text)):
            row = (row + [""] * 8)[:8]
            coords = row[5].split(",")
            parsed.append({
                "batch_id": row[0],
                "matched_address": row[4] or pd.NA,
                "x": coords[0] if len(coords) == 2 else pd.NA,
                "y": coords[1] if len(coords) == 2 else pd.NA,
                "qc_flag": {"Match": "ok", "No_Match": "no_match", "Tie": "tie"}.get(row[2], "parse_error"),
            })

        result_df = pd.DataFrame(parsed)
        if result_df.empty or result_df["batch_id"].duplicated().any():
            raise RuntimeError("Invalid Census batch response; batch not saved.")
        batch_out = batch.merge(result_df, on="batch_id", how="left", validate="one_to_one")
        if batch_out["qc_flag"].isna().any():
            raise RuntimeError("Incomplete Census batch response; batch not saved.")
        for col in ["x", "y"]:
            batch_out[col] = pd.to_numeric(batch_out[col], errors="coerce")
        valid = (
            batch_out["x"].between(-180, 180)
            & batch_out["y"].between(-90, 90)
            & batch_out["x"].ne(99.99)
            & batch_out["y"].ne(99.99)
        )
        batch_out.loc[~valid, ["x", "y"]] = pd.NA
        batch_out.loc[(batch_out["qc_flag"] == "ok") & ~valid, "qc_flag"] = "parse_error"
        batch_out.loc[batch_out["qc_flag"] != "ok", ["x", "y"]] = pd.NA
        batch_out = batch_out[CACHE_COLS]
        results.append(batch_out)

        combined = pd.concat([existing, *results], ignore_index=True)
        combined = combined.drop_duplicates("input_address", keep="last")
        if output_path is not None:
            combined.to_csv(output_path, index=False)
            print(f"Saved progress: {len(combined):,} addresses to {output_path}")

    if results:
        return pd.concat([existing, *results], ignore_index=True).drop_duplicates("input_address", keep="last")
    return existing
