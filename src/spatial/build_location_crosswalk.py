"""Build reusable property geography crosswalk from prepared TIGER boundaries."""
from pathlib import Path
import geopandas as gpd
import pandas as pd
from src.census.build_census_crosswalk import STATES, YEAR


def build_location_crosswalk(
    geocoded_path: str | Path,
    tiger_dir: str | Path,
    output_path: str | Path,
) -> Path:
    """Build the property-to-Census-geography crosswalk."""
    geocoded_path = Path(geocoded_path)
    tiger_dir = Path(tiger_dir)
    output_path = Path(output_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    tract_frames = []

    for state_abbr, state_fips in STATES.items():
        shapefile_path = tiger_dir / state_abbr / f"tl_{YEAR}_{state_fips}_tract.shp"
        state_tracts = gpd.read_file(shapefile_path)[["GEOID", "geometry"]]
        tract_frames.append(state_tracts)

    census_tracts = gpd.GeoDataFrame(
        pd.concat(tract_frames, ignore_index=True),
        geometry="geometry",
        crs=tract_frames[0].crs,
    )

    policy_columns = [
        "policy_search_nbr",
        "building_key",
        "latitude",
        "longitude",
    ]
    geocode_keys = ["policy_search_nbr", "building_key"]

    df_geo = pd.read_csv(geocoded_path, usecols=policy_columns)
    df_geo["latitude"] = pd.to_numeric(df_geo["latitude"], errors="coerce")
    df_geo["longitude"] = pd.to_numeric(df_geo["longitude"], errors="coerce")
    df_geo["has_lat_lon"] = (
        df_geo["latitude"].notna()
        & df_geo["longitude"].notna()
    )

    df_geo = df_geo.sort_values(
        geocode_keys + ["has_lat_lon"],
        ascending=[True, True, False],
    )

    policy_locations = (
        df_geo
        .drop_duplicates(subset=geocode_keys, keep="first")
        [policy_columns]
        .copy()
    )

    valid_coordinates = policy_locations[
        policy_locations["latitude"].notna()
        & policy_locations["longitude"].notna()
    ].copy()

    policy_points = gpd.GeoDataFrame(
        valid_coordinates,
        geometry=gpd.points_from_xy(
            valid_coordinates["longitude"],
            valid_coordinates["latitude"],
        ),
        crs="EPSG:4326",
    ).to_crs(census_tracts.crs)

    policy_tracts = gpd.sjoin(
        policy_points,
        census_tracts,
        how="left",
        predicate="within",
    )

    output_columns = [
        "policy_search_nbr",
        "building_key",
    ]

    matched = (
        policy_tracts[output_columns + ["GEOID"]]
        .rename(columns={"GEOID": "tract_geoid"})
        .copy()
    )

    missing_coordinates = policy_locations[
        policy_locations["latitude"].isna()
        | policy_locations["longitude"].isna()
    ][output_columns].copy()
    missing_coordinates["tract_geoid"] = pd.NA

    crosswalk = pd.concat(
        [matched, missing_coordinates],
        ignore_index=True,
    ).sort_values(geocode_keys)

    crosswalk["tract_geoid"] = crosswalk["tract_geoid"].astype("string")
    crosswalk["county_fips"] = crosswalk["tract_geoid"].str[:5]

    place_frames = []
    for state_abbr, state_fips in STATES.items():
        shapefile_path = tiger_dir / state_abbr / f"tl_{YEAR}_{state_fips}_place.shp"
        place_frames.append(gpd.read_file(shapefile_path)[["GEOID", "geometry"]])

    census_places = gpd.GeoDataFrame(
        pd.concat(place_frames, ignore_index=True),
        geometry="geometry",
        crs=place_frames[0].crs,
    )
    policy_places = gpd.sjoin(
        policy_points.to_crs(census_places.crs),
        census_places,
        how="left",
        predicate="within",
    )
    places = policy_places[geocode_keys + ["GEOID"]].rename(
        columns={"GEOID": "place_geoid"}
    )
    crosswalk = crosswalk.merge(places, on=geocode_keys, how="left", validate="one_to_one")
    crosswalk["place_geoid"] = crosswalk["place_geoid"].astype("string")
    assert len(crosswalk) == len(policy_locations)
    crosswalk.to_csv(output_path, index=False)
    print(f"Matched {crosswalk['county_fips'].notna().sum():,} rows to a county")
    print(f"Matched {crosswalk['place_geoid'].notna().sum():,} rows to a Census place")

    matched_count = crosswalk["tract_geoid"].notna().sum()
    print(f"Saved {len(crosswalk):,} rows to {output_path}")
    print(f"Matched {matched_count:,} rows to a Census tract")

    return output_path

