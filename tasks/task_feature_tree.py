"""Build shared Meta/WRI tree canopy features."""

import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd
from tqdm import tqdm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LOCAL_DATA_ROOT
from src.spatial.meta_tree_height import (
    FEATURES,
    S3_BASE,
    assign_tiles,
    load_tiles,
    process_tile,
)


KEYS = ["policy_search_nbr", "building_key"]
COORDS = ["latitude", "longitude"]
CACHE_COLS = KEYS + COORDS + ["tile"] + FEATURES

RADIUS_M = 100

CACHE_PATH = LOCAL_DATA_ROOT / "interim" / "spatial" / "tree" / "tree_features_metawri.csv"
INTERIM = LOCAL_DATA_ROOT / "interim" / "spatial" / "tree"
INDEX_PATH = INTERIM / "tiles.geojson"
OUTPUT_PATH = LOCAL_DATA_ROOT / "final" / "features" / "features_tree.csv"

_TREE_DEPENDENCIES = {
    "policy_geocoded": LOCAL_DATA_ROOT / "final" / "policy_geocoded.csv",
    "tree_code": PROJECT_ROOT / "src" / "spatial" / "meta_tree_height.py",
}


def get_tiles():
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)

    if not INDEX_PATH.exists():
        temp = INDEX_PATH.with_suffix(".tmp")
        subprocess.run(
            ["curl.exe", "-fL", f"{S3_BASE}/tiles.geojson", "-o", str(temp)],
            check=True,
        )
        temp.replace(INDEX_PATH)

    return load_tiles(INDEX_PATH)


def process_locations(df, tiles):
    ordered = df.sort_values(KEYS)[KEYS + COORDS + ["tile"]]

    digest = hashlib.sha256(
        pd.util.hash_pandas_object(ordered, index=False).values.tobytes()
    )
    digest.update(f"{S3_BASE}|{RADIUS_M}|tree-features-v2".encode())

    folder = INTERIM / f"run_{digest.hexdigest()[:16]}"
    folder.mkdir(parents=True, exist_ok=True)

    outputs = []
    failed = []

    with tqdm(total=len(df), desc="Properties", unit="property") as bar:
        for tile_id, group in df.groupby("tile", sort=True):
            checkpoint = folder / f"tile_{tile_id}.parquet"

            try:
                if checkpoint.exists():
                    result = pd.read_parquet(checkpoint)

                    if (
                        len(result) != len(group)
                        or set(map(tuple, result[KEYS].to_numpy()))
                        != set(map(tuple, group[KEYS].to_numpy()))
                    ):
                        raise ValueError(f"Checkpoint keys mismatch: {tile_id}")

                else:
                    result = process_tile(group, tiles, RADIUS_M)
                    temp = checkpoint.with_suffix(".tmp.parquet")
                    result.to_parquet(temp, index=False)
                    temp.replace(checkpoint)

                outputs.append(result)
                bar.update(len(group))

            except Exception as exc:
                failed.append((tile_id, str(exc)))
                tqdm.write(f"FAILED tile {tile_id}: {exc}")

    if failed:
        raise RuntimeError(
            f"{len(failed)} tiles failed. Rerun to retry. "
            f"First error: {failed[0]}"
        )

    return pd.concat(outputs, ignore_index=True)


def task_feature_tree(
    dependencies=_TREE_DEPENDENCIES,
    produces=OUTPUT_PATH,
) -> None:
    """Update the tree extraction cache and build property features."""

    df_geo = pd.read_csv(
        dependencies["policy_geocoded"],
        dtype={key: "string" for key in KEYS},
        usecols=KEYS + COORDS,
    )

    valid = (
        df_geo["latitude"].between(-90, 90)
        & df_geo["longitude"].between(-180, 180)
    )

    df_valid = df_geo.loc[valid].copy()

    if CACHE_PATH.exists():
        cache = pd.read_csv(
            CACHE_PATH,
            dtype={**{key: "string" for key in KEYS}, "tile": "string"},
        )
    else:
        cache = pd.DataFrame(columns=CACHE_COLS)

    df = df_valid.merge(
        cache,
        on=KEYS,
        how="left",
        suffixes=("", "_old"),
        validate="one_to_one",
    )

    same = (
        df["latitude"].round(6).eq(df["latitude_old"].round(6))
        & df["longitude"].round(6).eq(df["longitude_old"].round(6))
    )

    retained = df.loc[
        same, KEYS + ["latitude_old", "longitude_old"] + ["tile"] + FEATURES
    ].rename(columns={
        "latitude_old": "latitude",
        "longitude_old": "longitude",
    })

    pending = df.loc[~same, KEYS + COORDS].copy()

    print(f"Total properties: {len(df_geo):,}")
    print(f"Without valid coordinates: {(~valid).sum():,}")
    print(f"Reused tree features: {len(retained):,}")
    print(f"New extraction needed: {len(pending):,}")

    outputs = [retained]

    if not pending.empty:
        tiles = get_tiles()
        pending = assign_tiles(pending, tiles)

        matched = pending["tile"].notna()

        print(f"Without tile coverage: {(~matched).sum():,}")

        if matched.any():
            results = process_locations(pending.loc[matched], tiles)
            outputs.append(results[CACHE_COLS])

        unmatched = pending.loc[~matched].copy()
        unmatched[FEATURES] = float("nan")
        outputs.append(unmatched[CACHE_COLS])

    cache = pd.concat(outputs, ignore_index=True)

    final = df_geo[KEYS].merge(
        cache[KEYS + FEATURES],
        on=KEYS,
        how="left",
        validate="one_to_one",
    )

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    produces.parent.mkdir(parents=True, exist_ok=True)

    cache.to_csv(CACHE_PATH, index=False)
    final.to_csv(produces, index=False)

    print(f"Cached properties: {len(cache):,}")
    print(f"Final properties: {len(final):,}")
    print(f"Missing tree features: {final[FEATURES].isna().any(axis=1).sum():,}")