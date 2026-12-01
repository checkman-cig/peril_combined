"""Meta/WRI CHMv2 canopy height features for circular property buffers."""
import math
from contextlib import ExitStack

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.windows import Window, from_bounds
from shapely.geometry import Point

S3_BASE = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/dinov3_global_chm_v2_ml3"
FEATURES = ["canopy_pct_gt4m", "canopy_pct_gt12m", "p90_tree_height_m", "max_tree_height_m"]
TRANSFORMER = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)


def load_tiles(path):
    tiles = gpd.read_file(path)[["tile", "geometry"]].to_crs("EPSG:3857")
    if tiles.tile.duplicated().any():
        raise ValueError("Duplicate tile IDs in tile index")
    return tiles.reset_index(drop=True)


def assign_tiles(df, tiles):
    points = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df.longitude, df.latitude), crs="EPSG:4326"
    ).to_crs(tiles.crs)
    matched = gpd.sjoin(points, tiles, how="left", predicate="intersects")
    # Points exactly on a tile edge can match two polygons; select one primary tile.
    matched = matched.sort_values("tile", kind="stable").loc[lambda d: ~d.index.duplicated()]
    return matched.drop(columns=["geometry", "index_right"]).reset_index(drop=True)


def read_circle(src, x, y, radius):
    left = max(x - radius, src.bounds.left)
    bottom = max(y - radius, src.bounds.bottom)
    right = min(x + radius, src.bounds.right)
    top = min(y + radius, src.bounds.top)

    if left >= right or bottom >= top:
        return np.empty(0, dtype=np.uint8)

    window = from_bounds(left, bottom, right, top, src.transform)
    window = window.round_offsets().round_lengths()

    # Skip windows with no valid pixel overlap
    bounds = Window(0, 0, src.width, src.height)

    if not rasterio.windows.intersect(window, bounds):
        return np.empty(0, dtype=np.uint8)

    window = window.intersection(bounds)

    if window.width <= 0 or window.height <= 0:
        return np.empty(0, dtype=np.uint8)

    data = src.read(1, window=window, masked=True)

    rows, cols = np.indices(data.shape)
    transform = src.window_transform(window)

    xs = transform.c + (cols + 0.5) * transform.a
    ys = transform.f + (rows + 0.5) * transform.e

    inside = (xs - x) ** 2 + (ys - y) ** 2 <= radius ** 2

    return data[inside].compressed()


def process_tile(group, tiles, radius_m):
    records = []
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with ExitStack() as stack:
            opened = {}
            for row in group.itertuples(index=False):
                x, y = TRANSFORMER.transform(row.longitude, row.latitude)
                radius = radius_m / math.cos(math.radians(row.latitude))
                neighbors = tiles.iloc[tiles.sindex.query(Point(x, y).buffer(radius), predicate="intersects")]
                parts = []
                for tile_id in neighbors.tile.astype(str):
                    if tile_id not in opened:
                        url = f"/vsicurl/{S3_BASE}/chm/{tile_id}.tif"
                        opened[tile_id] = stack.enter_context(rasterio.open(url))
                    parts.append(read_circle(opened[tile_id], x, y, radius))

                heights = np.concatenate(parts) if parts else np.empty(0, dtype=np.uint8)
                trees = heights[heights > 4]
                records.append({
                    "policy_search_nbr": row.policy_search_nbr,
                    "building_key": row.building_key,
                    "latitude": row.latitude,
                    "longitude": row.longitude,
                    "tile": row.tile,
                    "canopy_pct_gt4m": 100 * np.mean(heights > 4) if len(heights) else np.nan,
                    "canopy_pct_gt12m": 100 * np.mean(heights > 12) if len(heights) else np.nan,
                    "p90_tree_height_m": float(np.percentile(trees, 90)) if len(trees) else (0.0 if len(heights) else np.nan),
                    "max_tree_height_m": float(trees.max()) if len(trees) else (0.0 if len(heights) else np.nan),
                    "valid_pixels": len(heights),
                    "tiles_read": len(neighbors),
                })
    return pd.DataFrame.from_records(records)
