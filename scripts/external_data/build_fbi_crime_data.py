"""Build FBI theft geographic features (Stages 1-3).
Run from the project root:
    python scripts/external_data/build_fbi_crime_data.py
    python scripts/external_data/build_fbi_crime_data.py --refresh
Archives are downloaded into memory only when refreshing.
"""
from pathlib import Path
import sys
import argparse
from io import BytesIO
from zipfile import ZipFile
from collections import defaultdict
import pandas as pd
import geopandas as gpd
import requests
from tqdm.auto import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.config import LOCAL_DATA_ROOT

STATES = {'AZ', 'CA', 'NV', 'OR', 'WA'}
FIPS = ['04', '06', '32', '41', '53']
STATE_BYTES = {s.encode() for s in STATES}
ENDPOINT = 'https://cde.ucr.cjis.gov/LATEST/s3/signedurl'
OUT = LOCAL_DATA_ROOT / 'raw' / 'crime' / 'fbi'
SUPP_COLS = ['robbery', 'burglary', 'residential_burglary', 'larceny', 'theft_from_building']
NIBRS_COLS = ['vandalism', 'residential_vandalism', 'residential_theft', 'residential_theft_from_building']
NEGATIVE = dict(zip('}JKLMNOPQR', '0123456789'))


def build_crosswalk():
    path = LOCAL_DATA_ROOT / 'raw/crime/ICPSR_35158/DS0001/35158-0001-Data.txt'
    fields = {
        'fplace': (5, 10), 'state_fips': (10, 12), 'county_fips': (12, 15),
        'county_geoid': (15, 20), 'ori9': (20, 29), 'ori7': (29, 36),
        'agency_name': (36, 86), 'state_name': (91, 111), 'county_name': (111, 144),
        'partof': (201, 202), 'agency_type': (202, 205), 'subtype1': (205, 208),
        'subtype2': (208, 211), 'govid': (211, 220), 'government_name': (220, 270),
        'comment': (512, 712),
    }
    lines = path.read_text(encoding='latin-1').splitlines()
    assert {len(line) for line in lines} == {824}
    df = pd.DataFrame({k: [line[a:b].strip() for line in lines] for k, (a, b) in fields.items()})
    df = df[df.state_fips.isin(FIPS)].copy()
    df['fplace'] = df.fplace.str.zfill(5)
    df['place_geoid'] = df.state_fips + df.fplace
    base = 'https://www2.census.gov/geo/tiger/TIGER2025'
    place_ids = set()
    for state in FIPS:
        place_ids.update(gpd.read_file(f'{base}/PLACE/tl_2025_{state}_place.zip')['GEOID'])
    counties = gpd.read_file(f'{base}/COUNTY/tl_2025_us_county.zip')
    df['valid_place'] = df.place_geoid.isin(place_ids)
    df['valid_county'] = df.county_geoid.isin(counties.GEOID)
    df['include_place'] = df.agency_type.eq('0') & df.valid_place
    df['include_county'] = df.agency_type.isin(['0', '1']) & df.valid_county
    for col in ['ori7', 'ori9']:
        assert not df.loc[~df[col].isin(['-1', '']), col].duplicated().any()
    print('Crosswalk:', len(df), df.include_place.sum(), df.include_county.sum())
    return df


def download_archive(product, year):
    key = f'master_files/{product}/{product}-{year}.zip'
    signed = requests.get(ENDPOINT, params={'key': key})
    signed.raise_for_status()
    buffer = BytesIO()
    with requests.get(signed.json()[key], stream=True) as response:
        response.raise_for_status()
        with tqdm(total=int(response.headers['Content-Length']), unit='B', unit_scale=True, desc=f'{product} {year}') as bar:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                buffer.write(chunk)
                bar.update(len(chunk))
    return ZipFile(buffer)


def parse_count(value):
    value = value.strip()
    if value[-1:] in NEGATIVE:
        return -int(value[:-1] + NEGATIVE[value[-1]])
    return int(value or 0)


def parse_supplement(records, year):
    lengths = {len(line) for line in records}
    assert lengths in ({9093}, {13125}), lengths
    block = (len(records[0]) - 57) // 12
    rows = []
    for record_id, line in enumerate(records):
        state = line[3:5]
        if state not in STATES:
            continue
        for month in range(12):
            offset = month * block
            def count(a, b):
                return parse_count(line[a+offset:b+offset])
            rows.append(dict(record_id=record_id, ori7=line[3:10], state=state,
                agency_name=line[18:42].strip(), population=int(line[48:57]),
                year=year, month=month+1, reported=line[57+offset]=='1',
                robbery=count(121,128), burglary=count(170,177),
                residential_burglary=count(128,135)+count(135,142)+count(142,149),
                larceny=count(198,205), theft_from_building=count(254,261)))
    return pd.DataFrame(rows)


def parse_nibrs(zf, year):
    headers = []
    counts = defaultdict(lambda: [0, 0, 0, 0])
    theft_codes = {f'23{c}'.encode() for c in 'ABCDEFGH'}
    with zf.open(zf.namelist()[0]) as f:
        for line in f:
            if line[4:6] not in STATE_BYTES:
                continue
            segment = line[:2]
            ori9 = line[4:13].decode()
            if segment == b'BH':
                headers.append(dict(ori9=ori9, state=ori9[:2],
                    agency_name=line[41:71].decode('latin-1').strip(),
                    population=int(line[105:114]), months_reported=int(line[227:229]), year=year))
            elif segment == b'02' and int(line[25:29]) == year:
                offense = line[33:36]
                residential = line[40:42] == b'20'
                if offense == b'290':
                    counts[ori9][0] += 1
                    counts[ori9][1] += int(residential)
                elif residential and offense in theft_codes:
                    counts[ori9][2] += 1
                    counts[ori9][3] += int(offense == b'23D')
    df_headers = pd.DataFrame(headers)
    df_counts = pd.DataFrame.from_dict(counts, orient='index', columns=NIBRS_COLS).rename_axis('ori9').reset_index()
    missing = set(counts) - set(df_headers.ori9)
    if missing:
        raise ValueError(f'{year}: relevant offense agencies without headers: {sorted(missing)}')
    result = df_headers.merge(df_counts, on='ori9', how='left', validate='one_to_one')
    result[NIBRS_COLS] = result[NIBRS_COLS].fillna(0).astype(int)
    return result


def refresh_inputs():
    OUT.mkdir(parents=True, exist_ok=True)
    build_crosswalk().to_csv(OUT / 'leaic_crosswalk.csv', index=False)
    annual = []
    for year in range(2012, 2026):
        with download_archive('supp', year) as zf:
            member = next(n for n in zf.namelist() if n.lower().endswith(('.txt', '.dat')))
            annual.append(parse_supplement(zf.read(member).decode('latin-1').splitlines(), year))
    supp = pd.concat(annual, ignore_index=True)
    assert not supp.isna().any().any()
    print(supp[supp.reported].groupby('year')[SUPP_COLS].sum())
    print('Supplement records:', len(supp))
    supp.to_parquet(OUT / 'fbi_supplement_2012_2025.parquet', index=False)
    annual = []
    for year in range(2022, 2026):
        with download_archive('nibrs', year) as zf:
            annual.append(parse_nibrs(zf, year))
    nibrs = pd.concat(annual, ignore_index=True)
    assert not nibrs.isna().any().any()
    assert not nibrs.duplicated(['ori9', 'year']).any()
    assert nibrs.months_reported.between(0, 12).all()
    assert not (nibrs.months_reported.eq(0) & nibrs[NIBRS_COLS].sum(axis=1).gt(0)).any()
    assert not nibrs.residential_vandalism.gt(nibrs.vandalism).any()
    assert not nibrs.residential_theft_from_building.gt(nibrs.residential_theft).any()
    print(nibrs.groupby('year')[NIBRS_COLS].sum())
    print('NIBRS records:', len(nibrs))
    nibrs.to_parquet(OUT / 'fbi_nibrs_2022_2025.parquet', index=False)


def build_features():
    crosswalk = pd.read_csv(OUT / 'leaic_crosswalk.csv', dtype=str, keep_default_na=False)
    for col in ['include_place', 'include_county']:
        crosswalk[col] = crosswalk[col].eq('True')
    supp = pd.read_parquet(OUT / 'fbi_supplement_2012_2025.parquet')
    nibrs = pd.read_parquet(OUT / 'fbi_nibrs_2022_2025.parquet')
    supp = (supp[supp.reported]
            .groupby(['year', 'state', 'record_id', 'ori7', 'agency_name'], as_index=False)
            .agg(population=('population', 'first'), months_reported=('reported', 'sum'),
                 **{c: (c, 'sum') for c in SUPP_COLS}))
    geo_cols = ['agency_type', 'place_geoid', 'county_geoid', 'include_place', 'include_county']
    lookup7 = crosswalk[~crosswalk.ori7.isin(['-1', ''])].set_index('ori7')
    lookup9 = crosswalk[~crosswalk.ori9.isin(['-1', ''])].set_index('ori9')
    supp = supp.join(lookup7[geo_cols], on='ori7', validate='many_to_one')
    nibrs = nibrs.join(lookup9[geo_cols], on='ori9', validate='many_to_one')
    mask = nibrs.agency_type.isna() & nibrs.ori9.str.endswith('0X')
    for col in geo_cols:
        nibrs.loc[mask, col] = nibrs.loc[mask, 'ori9'].str[:7].map(lookup7[col])
    for data in [supp, nibrs]:
        data['population_years'] = data.population * data.months_reported / 12
    for level in ['place', 'county']:
        key = f'{level}_geoid'
        tables = []
        for data, cols, period, start in [
            (supp, SUPP_COLS, 'historical', 2012),
            (supp, SUPP_COLS, 'recent', 2022),
            (nibrs, NIBRS_COLS, 'recent', 2022),
        ]:
            eligible = data[data[f'include_{level}'].eq(True) &
                            data.population.gt(0) & data.months_reported.gt(0) &
                            data.year.between(start, 2025)]
            pooled = eligible.groupby(key)[['population_years'] + cols].sum()
            rates = 1000 * pooled[cols].div(pooled.population_years, axis=0)
            rates.columns = [f'theft_{c}_{period}_{level}' for c in cols]
            tables.append(rates)
            print(level, period, cols[0], len(rates))
        result = pd.concat(tables, axis=1).reset_index()
        assert result.shape[1] == 15 and result[key].is_unique
        assert result.iloc[:, 1:].ge(0).where(result.iloc[:, 1:].notna(), True).all().all()
        result.to_parquet(OUT / f'fbi_crime_{level}.parquet', index=False)
        print(level, result.shape)
        print(result.isna().sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Rebuild source extracts from FBI downloads and local LEAIC.')
    args = parser.parse_args()
    if args.refresh:
        refresh_inputs()
    build_features()


if __name__ == '__main__':
    main()
