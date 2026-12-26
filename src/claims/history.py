"""Claim-history tools for policy-building-year modeling features."""

import pandas as pd

from src.claims.common import clean_peril_loss_unit, require_columns


HISTORY_KEYS = [
    "policy_search_nbr",
    "building_key",
    "year",
]

PROPERTY_HISTORY_ISO_PERILS = {
    "Fire",
    "Breakdown",
    "Backup",
    "Leak/Burst",
    "Water NW",
    "Theft/Vandalism",
}

SYSTEM_HISTORY_ISO_PERILS = {
    "Breakdown",
    "Backup",
    "Leak/Burst",
    "Water NW",
}

FIRE_HISTORY_ISO_PERILS = {
    "Fire",
}

EXTERNAL_HAZARD_HISTORY_ISO_PERILS = {
    "Non-Water Storm",
    "Water Weather",
    "EQ",
}

HISTORY_OUTPUT_COLS = [
    *HISTORY_KEYS,
    "prior_property_claim_count",
    "years_since_last_property_claim",
    "prior_system_claim_count",
    "years_since_last_system_claim",
    "prior_fire_claim_count",
    "years_since_last_fire_claim",
    "prior_external_hazard_claim_count",
    "years_since_last_external_hazard_claim",
]

NON_CIG_HISTORY_OUTPUT_COLS = [
    *HISTORY_KEYS,
    "prior_non_cig_claim_count",
    "years_since_last_non_cig_claim",
    "prior_non_cig_surcharge_claim_count",
]

COMBINED_HISTORY_OUTPUT_COLS = [
    *HISTORY_OUTPUT_COLS,
    "prior_non_cig_claim_count",
    "years_since_last_non_cig_claim",
    "prior_non_cig_surcharge_claim_count",
]

NON_CIG_LOSS_HISTORY_QUERY = """
WITH loss_versions AS (
    SELECT
        dlh.loss_history,
        dp.policy_search_nbr,
        CASE
            WHEN dlh.dec_home IS NOT NULL
                THEN 'dh_' || TO_CHAR(dh.homeowner_unit)
            WHEN dlh.dec_dwelling_fire IS NOT NULL
                THEN 'df_' || TO_CHAR(ddf.dwelling_fire)
        END AS building_key,
        dlh.loss_date,
        dlh.loss_effective_date,
        dlh.loss_type,
        dlh.loss_amount,
        dlh.loss_surcharge,
        dlh.loss_catastrophe,
        dlh.source,
        ROW_NUMBER() OVER (
            PARTITION BY dlh.loss_history
            ORDER BY dlh.last_modified DESC
        ) AS row_nbr
    FROM dec_loss_history dlh
    JOIN dec_policy dp
        ON dlh.dec_policy = dp.dec_policy
    LEFT JOIN dec_home dh
        ON dlh.dec_home = dh.dec_home
    LEFT JOIN dec_dwelling_fire ddf
        ON dlh.dec_dwelling_fire = ddf.dec_dwelling_fire
    WHERE dlh.source IN ('Client/Agent', 'Loss History Report')
      AND dlh.loss_deleted = 0
      AND dp.quote_flag = 0
)
SELECT
    loss_history,
    policy_search_nbr,
    building_key,
    loss_date,
    loss_effective_date,
    loss_type,
    loss_amount,
    loss_surcharge,
    loss_catastrophe,
    source
FROM loss_versions
WHERE row_nbr = 1
"""


def load_non_cig_loss_history(engine):
    """Load the current version of each externally reported prior loss."""
    print("Loading non-CIG loss history")
    df = pd.read_sql(NON_CIG_LOSS_HISTORY_QUERY, engine)
    df.columns = df.columns.str.lower()

    df["loss_date"] = pd.to_datetime(df["loss_date"], errors="coerce")
    df["loss_effective_date"] = pd.to_datetime(
        df["loss_effective_date"],
        errors="coerce",
    )

    for col in ["policy_search_nbr", "building_key"]:
        df[col] = df[col].astype("string").str.strip()

    return df


def build_claim_history(
    df_peril_loss,
    df_policy_year,
    claim_history_years=100,
):
    """Build prior-claim history from classified financial rows."""

    df = clean_peril_loss_unit(df_peril_loss)

    require_columns(
        df,
        [
            "claim_nbr",
            "policy_search_nbr",
            "building_key",
            "date_of_loss",
            "catastrophe",
            "iso_peril",
            "iso_peril_original",
            "claim_desc",
        ],
        "peril_loss_unit",
    )
    require_columns(df_policy_year, HISTORY_KEYS, "policy_year")

    catastrophe_text = (
        df["catastrophe"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
    )
    df["catastrophe"] = catastrophe_text.isin(["yes", "true", "1", "y"])

    df = df.dropna(
        subset=[
            "claim_nbr",
            "policy_search_nbr",
            "building_key",
            "date_of_loss",
        ]
    ).copy()

    df["has_property_iso"] = df["iso_peril"].isin(PROPERTY_HISTORY_ISO_PERILS)
    df["has_system_iso"] = df["iso_peril"].isin(SYSTEM_HISTORY_ISO_PERILS)
    df["has_fire_iso"] = df["iso_peril"].isin(FIRE_HISTORY_ISO_PERILS)
    df["has_external_hazard_iso"] = df["iso_peril"].isin(
        EXTERNAL_HAZARD_HISTORY_ISO_PERILS
    )

    df["wildfire_fire"] = df["iso_peril"].eq("Wildfire")

    claim_keys = [
        "claim_nbr",
        "policy_search_nbr",
        "building_key",
    ]

    df_claims = (
        df
        .groupby(claim_keys, as_index=False, dropna=False)
        .agg(
            date_of_loss=("date_of_loss", "min"),
            catastrophe=("catastrophe", "max"),
            has_property_iso=("has_property_iso", "max"),
            has_system_iso=("has_system_iso", "max"),
            has_fire_iso=("has_fire_iso", "max"),
            has_external_hazard_iso=("has_external_hazard_iso", "max"),
            wildfire_fire=("wildfire_fire", "max"),
        )
    )

    noncat = ~df_claims["catastrophe"]

    df_claims["property_claim"] = (
        noncat
        & df_claims["has_property_iso"]
        & ~df_claims["wildfire_fire"]
    )
    df_claims["system_claim"] = noncat & df_claims["has_system_iso"]
    df_claims["fire_claim"] = (
        noncat
        & df_claims["has_fire_iso"]
        & ~df_claims["wildfire_fire"]
    )
    df_claims["external_hazard_claim"] = (
        df_claims["catastrophe"]
        | df_claims["has_external_hazard_iso"]
        | df_claims["wildfire_fire"]
    )

    df_history = (
        df_policy_year[HISTORY_KEYS]
        .drop_duplicates()
        .copy()
    )
    for col in ["policy_search_nbr", "building_key"]:
        df_history[col] = df_history[col].astype("string").str.strip()

    df_history["year"] = (
        pd.to_numeric(df_history["year"], errors="raise")
        .astype(int)
    )
    df_history["history_date"] = pd.to_datetime(
        df_history["year"].astype(str) + "-01-01"
    )
    df_history["history_window_start"] = (
        df_history["history_date"]
        - pd.DateOffset(years=claim_history_years)
    )

    entity_keys = ["policy_search_nbr", "building_key"]

    history_groups = [
        (
            "property_claim",
            "prior_property_claim_count",
            "years_since_last_property_claim",
        ),
        (
            "system_claim",
            "prior_system_claim_count",
            "years_since_last_system_claim",
        ),
        (
            "fire_claim",
            "prior_fire_claim_count",
            "years_since_last_fire_claim",
        ),
        (
            "external_hazard_claim",
            "prior_external_hazard_claim_count",
            "years_since_last_external_hazard_claim",
        ),
    ]

    for flag_col, count_col, recency_col in history_groups:
        last_claim_date_col = f"last_{flag_col}_date"
        cumulative_count_col = f"cumulative_{flag_col}_count"
        prior_window_count_col = f"prior_window_{flag_col}_count"
        window_claim_date_col = f"window_{flag_col}_date"

        df_group = df_claims.loc[
            df_claims[flag_col],
            entity_keys + ["date_of_loss"],
        ].copy()

        if df_group.empty:
            df_history[count_col] = 0
            df_history[recency_col] = pd.NA
            continue

        df_group = df_group.sort_values(
            ["date_of_loss", *entity_keys],
            kind="stable",
        )
        df_group[cumulative_count_col] = (
            df_group
            .groupby(entity_keys, dropna=False)
            .cumcount()
            + 1
        )
        df_group = df_group.rename(
            columns={"date_of_loss": last_claim_date_col}
        )

        df_history = pd.merge_asof(
            df_history.sort_values(
                ["history_date", *entity_keys],
                kind="stable",
            ),
            df_group.sort_values(
                [last_claim_date_col, *entity_keys],
                kind="stable",
            ),
            left_on="history_date",
            right_on=last_claim_date_col,
            by=entity_keys,
            direction="backward",
            allow_exact_matches=False,
        )

        df_history[recency_col] = (
            (df_history["history_date"] - df_history[last_claim_date_col]).dt.days
            / 365.25
        )

        df_window = df_group.rename(
            columns={
                last_claim_date_col: window_claim_date_col,
                cumulative_count_col: prior_window_count_col,
            }
        )

        df_history = pd.merge_asof(
            df_history.sort_values(
                ["history_window_start", *entity_keys],
                kind="stable",
            ),
            df_window.sort_values(
                [window_claim_date_col, *entity_keys],
                kind="stable",
            ),
            left_on="history_window_start",
            right_on=window_claim_date_col,
            by=entity_keys,
            direction="backward",
            allow_exact_matches=False,
        )

        df_history[count_col] = (
            df_history[cumulative_count_col].fillna(0)
            - df_history[prior_window_count_col].fillna(0)
        ).astype(int)

        df_history = df_history.drop(
            columns=[
                last_claim_date_col,
                cumulative_count_col,
                window_claim_date_col,
                prior_window_count_col,
            ]
        )

    return (
        df_history[HISTORY_OUTPUT_COLS]
        .sort_values(HISTORY_KEYS)
        .reset_index(drop=True)
    )


def build_non_cig_claim_history(
    df_non_cig_loss,
    df_policy_year,
    claim_history_years=100,
):
    """Build prior non-CIG loss history for every policy-building-year row."""
    require_columns(
        df_non_cig_loss,
        [
            "loss_history",
            "policy_search_nbr",
            "building_key",
            "loss_date",
            "loss_surcharge",
        ],
        "non-CIG loss history",
    )
    require_columns(df_policy_year, HISTORY_KEYS, "policy_year")

    df = df_non_cig_loss.dropna(
        subset=[
            "loss_history",
            "policy_search_nbr",
            "building_key",
            "loss_date",
        ]
    ).copy()

    for col in ["policy_search_nbr", "building_key"]:
        df[col] = df[col].astype("string").str.strip()

    df["loss_date"] = pd.to_datetime(df["loss_date"], errors="coerce")

    df["non_cig_claim"] = True
    df["non_cig_surcharge_claim"] = (
        pd.to_numeric(df["loss_surcharge"], errors="coerce")
        .eq(1)
    )

    df_history = (
        df_policy_year[HISTORY_KEYS]
        .drop_duplicates()
        .copy()
    )
    for col in ["policy_search_nbr", "building_key"]:
        df_history[col] = df_history[col].astype("string").str.strip()

    df_history["year"] = (
        pd.to_numeric(df_history["year"], errors="raise")
        .astype(int)
    )
    df_history["history_date"] = pd.to_datetime(
        df_history["year"].astype(str) + "-01-01"
    )
    df_history["history_window_start"] = (
        df_history["history_date"]
        - pd.DateOffset(years=claim_history_years)
    )

    entity_keys = ["policy_search_nbr", "building_key"]

    history_groups = [
        (
            "non_cig_claim",
            "prior_non_cig_claim_count",
            "years_since_last_non_cig_claim",
        ),
        (
            "non_cig_surcharge_claim",
            "prior_non_cig_surcharge_claim_count",
            None,
        ),
    ]

    for flag_col, count_col, recency_col in history_groups:
        last_claim_date_col = f"last_{flag_col}_date"
        cumulative_count_col = f"cumulative_{flag_col}_count"
        prior_window_count_col = f"prior_window_{flag_col}_count"
        window_claim_date_col = f"window_{flag_col}_date"

        df_group = df.loc[
            df[flag_col],
            entity_keys + ["loss_date"],
        ].copy()

        if df_group.empty:
            df_history[count_col] = 0
            if recency_col is not None:
                df_history[recency_col] = pd.NA
            continue

        df_group = df_group.sort_values(
            ["loss_date", *entity_keys],
            kind="stable",
        )
        df_group[cumulative_count_col] = (
            df_group
            .groupby(entity_keys, dropna=False)
            .cumcount()
            + 1
        )
        df_group = df_group.rename(
            columns={"loss_date": last_claim_date_col}
        )

        df_history = pd.merge_asof(
            df_history.sort_values(
                ["history_date", *entity_keys],
                kind="stable",
            ),
            df_group.sort_values(
                [last_claim_date_col, *entity_keys],
                kind="stable",
            ),
            left_on="history_date",
            right_on=last_claim_date_col,
            by=entity_keys,
            direction="backward",
            allow_exact_matches=False,
        )

        if recency_col is not None:
            df_history[recency_col] = (
                (
                    df_history["history_date"]
                    - df_history[last_claim_date_col]
                ).dt.days
                / 365.25
            )

        df_window = df_group.rename(
            columns={
                last_claim_date_col: window_claim_date_col,
                cumulative_count_col: prior_window_count_col,
            }
        )

        df_history = pd.merge_asof(
            df_history.sort_values(
                ["history_window_start", *entity_keys],
                kind="stable",
            ),
            df_window.sort_values(
                [window_claim_date_col, *entity_keys],
                kind="stable",
            ),
            left_on="history_window_start",
            right_on=window_claim_date_col,
            by=entity_keys,
            direction="backward",
            allow_exact_matches=False,
        )

        df_history[count_col] = (
            df_history[cumulative_count_col].fillna(0)
            - df_history[prior_window_count_col].fillna(0)
        ).astype(int)

        df_history = df_history.drop(
            columns=[
                last_claim_date_col,
                cumulative_count_col,
                window_claim_date_col,
                prior_window_count_col,
            ]
        )

    return (
        df_history[NON_CIG_HISTORY_OUTPUT_COLS]
        .sort_values(HISTORY_KEYS)
        .reset_index(drop=True)
    )


def append_configured_claim_history(df_peril_loss, df_history):
    """Append configured, positive-incurred histories with dual-date eligibility.

    The supplied history frame is the existing, sorted policy-year scaffold
    with its legacy predictors already calculated. Only new columns are added.
    """
    from src.claims import common as claims_common
    from src.config import HISTORY_GROUPS, PERIL_CONFIGS

    entity_keys = HISTORY_KEYS[:2]
    claim_keys = ["claim_nbr", *entity_keys, "a_year"]
    df = clean_peril_loss_unit(df_peril_loss)
    require_columns(
        df,
        claim_keys + ["date_of_loss", "opening_qtr", "iso_peril",
                      "iso_peril_original", "catastrophe", "loss_incurred"],
        "classified peril_loss_unit",
    )
    df["opening_qtr"] = pd.to_datetime(df["opening_qtr"], errors="coerce")

    # Secondary counts can be summed only over distinct base claim sets.
    iso_perils = [
        iso
        for config in PERIL_CONFIGS.values()
        for iso in config["iso_perils_included"]
    ]
    if len(iso_perils) != len(set(iso_perils)):
        raise ValueError("Configured base history perils have overlapping ISO membership.")

    base_events = {}
    for group, config in PERIL_CONFIGS.items():
        df_subset = claims_common.filter_claims_by_iso_peril(
            df, iso_perils=config["iso_perils_included"]
        )
        df_claims = claims_common.aggregate_to_claim_level(
            df_subset,
            iso_peril_group=config["peril_model_label"],
            iso_perils=config["iso_perils_included"],
        )
        df_claims = claims_common.apply_catastrophe_filter(
            df_claims, exclude_catastrophe=config["exclude_catastrophe"]
        )

        # Keep opening information at exactly the existing target claim grain.
        # Do not impute dates or silently discard eligible claims with bad dates.
        df_dates = (
            df_subset.groupby(claim_keys, as_index=False, dropna=False)
            .agg(
                opening_qtr=("opening_qtr", "min"),
                opening_max=("opening_qtr", "max"),
                opening_count=("opening_qtr", "count"),
                loss_min=("date_of_loss", "min"),
                loss_max=("date_of_loss", "max"),
                loss_count=("date_of_loss", "count"),
                row_count=("opening_qtr", "size"),
            )
        )
        df_claims = df_claims[claim_keys + ["date_of_loss"]].merge(
            df_dates, on=claim_keys, how="left", validate="one_to_one"
        )
        invalid = (
            df_claims[claim_keys].isna().any(axis=1)
            | df_claims[claim_keys[:-1]].eq("").any(axis=1)
            | df_claims["opening_qtr"].isna()
            | ~df_claims["opening_qtr"].dt.is_quarter_end
            | df_claims["opening_qtr"].ne(df_claims["opening_max"])
            | df_claims["opening_count"].ne(df_claims["row_count"])
            | df_claims["date_of_loss"].isna()
            | df_claims["loss_min"].ne(df_claims["loss_max"])
            | df_claims["loss_count"].ne(df_claims["row_count"])
            | df_claims["date_of_loss"].dt.year.ne(df_claims["a_year"])
        ).fillna(True)
        if invalid.any():
            raise ValueError(
                f"{group}: {int(invalid.sum()):,} eligible claims have invalid "
                "keys, loss dates or missing/conflicting/invalid opening quarters."
            )

        # Annual cutoffs and recency use calendar dates, not times of day.
        df_claims["date_of_loss"] = df_claims["date_of_loss"].dt.normalize()
        df_claims["opening_qtr"] = df_claims["opening_qtr"].dt.normalize()
        base_events[group] = df_claims[claim_keys + ["date_of_loss", "opening_qtr"]]

    # Each individual claim must occur at most once per policy-building across
    # all base groups and accident years, even when financial rows are repeated.
    df_events = pd.concat(base_events.values(), ignore_index=True)
    if df_events.duplicated(["claim_nbr", *entity_keys]).any():
        raise ValueError("Duplicate eligible claim events across base groups or accident years.")

    history_index = pd.MultiIndex.from_frame(df_history[HISTORY_KEYS])
    years = sorted(df_history["year"].unique())

    for group, df_claims in base_events.items():
        annual_history = []
        for year in years:
            reference_date = pd.Timestamp(year=int(year), month=1, day=1)
            window_start = pd.Timestamp(year=int(year) - 5, month=1, day=1)
            prior = df_claims.loc[
                (df_claims["date_of_loss"] < reference_date)
                & (df_claims["opening_qtr"] < reference_date)
            ]
            if prior.empty:
                continue

            stats = prior.groupby(entity_keys)["date_of_loss"].agg(
                count_lifetime="size", latest_loss="max"
            )
            recent = prior.loc[prior["date_of_loss"] >= window_start]
            stats["count_5yr"] = (
                recent.groupby(entity_keys).size().reindex(stats.index, fill_value=0)
            )
            stats["years_since_last"] = (
                (reference_date - stats["latest_loss"]).dt.days / 365.25
            )
            stats["year"] = year
            annual_history.append(stats.drop(columns="latest_loss").reset_index())

        # Aggregate only eligible events each year, then align once to the full
        # scaffold. Never expand all policy-years against all transaction rows.
        if annual_history:
            stats = (
                pd.concat(annual_history, ignore_index=True)
                .set_index(HISTORY_KEYS)
                .reindex(history_index)
            )
            for suffix in ["count_lifetime", "count_5yr"]:
                df_history[f"history_{group}_{suffix}"] = (
                    stats[suffix].fillna(0).astype(int).to_numpy()
                )
            df_history[f"history_{group}_years_since_last"] = (
                stats["years_since_last"].to_numpy()
            )
        else:
            df_history[f"history_{group}_count_lifetime"] = 0
            df_history[f"history_{group}_count_5yr"] = 0
            df_history[f"history_{group}_years_since_last"] = float("nan")

    for group, members in HISTORY_GROUPS.items():
        if (not members or group in PERIL_CONFIGS
                or len(members) != len(set(members))
                or not set(members).issubset(PERIL_CONFIGS)):
            raise ValueError(f"Invalid base members for secondary history group {group}.")
        for suffix in ["count_lifetime", "count_5yr"]:
            df_history[f"history_{group}_{suffix}"] = df_history[
                [f"history_{member}_{suffix}" for member in members]
            ].sum(axis=1)
        df_history[f"history_{group}_years_since_last"] = df_history[
            [f"history_{member}_years_since_last" for member in members]
        ].min(axis=1)

    return df_history


def build_combined_claim_history(
    df_peril_loss,
    df_non_cig_loss,
    df_policy_year,
    claim_history_years=100,
):
    """Combine unchanged legacy histories and configured prior-claim predictors."""
    df_history = build_claim_history(
        df_peril_loss=df_peril_loss,
        df_policy_year=df_policy_year,
        claim_history_years=claim_history_years,
    )

    df_non_cig_history = build_non_cig_claim_history(
        df_non_cig_loss=df_non_cig_loss,
        df_policy_year=df_policy_year,
        claim_history_years=claim_history_years,
    )

    df_history = df_history.merge(
        df_non_cig_history,
        on=HISTORY_KEYS,
        how="left",
        validate="one_to_one",
    )

    df_history = (
        df_history[COMBINED_HISTORY_OUTPUT_COLS]
        .sort_values(HISTORY_KEYS)
        .reset_index(drop=True)
    )
    return append_configured_claim_history(df_peril_loss, df_history)
