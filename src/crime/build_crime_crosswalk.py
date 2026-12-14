"""Assign properties to the supplied crime jurisdiction and neighborhood polygons."""
from pathlib import Path
import geopandas as gpd
import pandas as pd


def build_crime_crosswalk(geocoded_path: str | Path, gpkg_path: str | Path, output_path: str | Path) -> Path:
    keys = ["policy_search_nbr", "building_key"]
    columns = keys + ["latitude", "longitude"]
    locations = pd.read_csv(geocoded_path, usecols=columns)
    for col in ["latitude", "longitude"]:
        locations[col] = pd.to_numeric(locations[col], errors="coerce")
    locations["has_lat_lon"] = locations[["latitude", "longitude"]].notna().all(axis=1)
    locations = locations.sort_values(keys + ["has_lat_lon"], ascending=[True, True, False])
    locations = locations.drop_duplicates(keys, keep="first")
    valid = locations.loc[locations["has_lat_lon"], columns].copy()
    points = gpd.GeoDataFrame(valid, geometry=gpd.points_from_xy(valid.longitude, valid.latitude), crs="EPSG:4326")
    crosswalk = locations[keys].copy()

    for layer, identifier in [("v1_jurisdictions", "jurisdiction_id"), ("v2_tract_pieces", "v2_piece_id")]:
        polygons = gpd.read_file(gpkg_path, layer=layer)[[identifier, "geometry"]]
        matched = gpd.sjoin(points.to_crs(polygons.crs), polygons, how="left", predicate="within")
        crosswalk = crosswalk.merge(matched[keys + [identifier]], on=keys, how="left", validate="one_to_one")
        crosswalk[identifier] = crosswalk[identifier].astype("string")
        print(f"Matched {crosswalk[identifier].notna().sum():,} properties to {layer}")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    crosswalk.to_csv(output_path, index=False)
    print(f"Saved {len(crosswalk):,} rows to {output_path}")
    return output_path
