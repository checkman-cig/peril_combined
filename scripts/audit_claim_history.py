"""Read-only Stage 1 audit for CLAIM_HISTORY_REDESIGN.md, section 7.

Place in the existing repository's scripts/ directory and run from its root.
Reads the current actuarial tables and policy_year.csv. Writes aggregate audit
results and selected local code excerpts to one TAR; never rewrites inputs.
"""
from pathlib import Path
import ast
import hashlib
import importlib.util
import tarfile
from datetime import datetime
import sys

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import LOCAL_DATA_ROOT
from src.claims import common
from src.claims.classification import classify_claims

OUT = Path(LOCAL_DATA_ROOT) / "output" / "claim_history_audit"
KEYS = ["policy_search_nbr", "building_key"]
CLAIM = ["business_line", "claim_nbr"]
EVENT = CLAIM + KEYS + ["a_year"]
LINES = {"Homeowner": "HOC", "Dwelling Fire": "DFC"}
BASE = {
    "Fire": "home_fire",
    "Non-Water Storm": "storm",
    "Water Weather": "storm",
    "Theft/Vandalism": "theft_vandalism",
    "Liability": "liability",
    "Breakdown": "mechanical_water",
    "Backup": "mechanical_water",
    "Leak/Burst": "mechanical_water",
    "Water NW": "mechanical_water",
    "Wildfire": "wildfire",
}
# Audit strata only. CAT is not filtered for unapproved future groups.
YEARS = range(2012, 2027)
# The archived SQL's 30-accident-year branch covers 1996+ at 2025-12-31.
# Earlier losses may be left-truncated. This is a diagnostic marker only.
ARCHIVE_FULL_START = 1996


def quarter_end(s):
    return s.dt.to_period("Q").dt.end_time.dt.normalize()


def summarize(df, by, flags, extras=None):
    named = {"records": (flags[0], "size")}
    named.update({col: (col, "sum") for col in flags})
    if extras:
        named.update(extras)
    return df.groupby(by, dropna=False, observed=True).agg(**named).reset_index()


def build_audit(raw, policy):
    # The production classifier sees every financial row, exactly once.
    x = common.clean_peril_loss_unit(classify_claims(raw))
    common.require_columns(x, EVENT + ["date_of_loss", "opening_qtr", "trans_qtr",
                           "c_year", "iso_peril", "catastrophe", "loss_incurred"],
                           "classified actuarial rows")
    x["business_line"] = x["business_line"].map(LINES)
    x["base_group"] = x["iso_peril"].map(BASE).fillna("outside_six_groups")
    x["opening_qtr"] = pd.to_datetime(x["opening_qtr"], errors="coerce")
    x["trans_qtr"] = pd.to_datetime(x["trans_qtr"], errors="coerce")
    x["loss_missing"] = x["date_of_loss"].isna()
    x["opening_missing"] = x["opening_qtr"].isna()
    x["trans_missing"] = x["trans_qtr"].isna()
    x["opening_not_qend"] = (~x["opening_missing"] &
        x["opening_qtr"].ne(quarter_end(x["opening_qtr"])))
    x["trans_not_qend"] = (~x["trans_missing"] &
        x["trans_qtr"].ne(quarter_end(x["trans_qtr"])))
    x["loss_year_bad"] = (x["a_year"].isna() | x["loss_missing"] |
        x["a_year"].ne(x["date_of_loss"].dt.year)).fillna(True)
    x["trans_year_bad"] = (x["c_year"].isna() | x["trans_missing"] |
        x["c_year"].ne(x["trans_qtr"].dt.year)).fillna(True)
    x["trans_before_loss_qtr"] = x["trans_qtr"].lt(quarter_end(x["date_of_loss"]))
    x["positive_row"] = x["loss_incurred"].gt(0)
    x["negative_row"] = x["loss_incurred"].lt(0)
    x["zero_row"] = x["loss_incurred"].eq(0)
    x["missing_incurred"] = x["loss_incurred"].isna()
    x["missing_entity"] = x[KEYS].isna().any(axis=1) | x[KEYS].eq("").any(axis=1)

    tx_flags = ["trans_missing", "trans_not_qend", "trans_year_bad",
                "trans_before_loss_qtr", "positive_row", "negative_row",
                "zero_row", "missing_incurred"]
    transaction = summarize(x, ["business_line", "base_group", "catastrophe", "c_year"],
        tx_flags, {"min_trans_qtr": ("trans_qtr", "min"),
                   "max_trans_qtr": ("trans_qtr", "max"),
                   "net_incurred": ("loss_incurred", "sum")})

    # Classifier-level consistency and claim number collisions.
    claim_meta = x.groupby(CLAIM, dropna=False).agg(
        claim_loss_dates=("date_of_loss", lambda s: s.nunique(dropna=False)),
        claim_opening_dates=("opening_qtr", lambda s: s.nunique(dropna=False)),
        claim_accident_years=("a_year", lambda s: s.nunique(dropna=False)),
        claim_iso_labels=("iso_peril", lambda s: s.nunique(dropna=False)),
    ).reset_index()
    claim_meta["claim_date_conflict"] = claim_meta[["claim_loss_dates",
        "claim_opening_dates", "claim_accident_years"]].gt(1).any(axis=1)
    entity_counts = x[CLAIM + KEYS].drop_duplicates().groupby(CLAIM, dropna=False).size()
    claim_meta = claim_meta.merge(entity_counts.rename("entities").reset_index(),
                                  on=CLAIM, validate="one_to_one")
    crossline = claim_meta.groupby("claim_nbr")["business_line"].nunique()

    # The audit retains both positive and nonpositive final balances. The event
    # key is the production target claim key plus line for collision detection.
    x["event_id"] = x.groupby(EVENT, dropna=False, sort=False).ngroup()
    row_flags = ["loss_missing", "opening_missing", "trans_missing",
        "opening_not_qend", "trans_not_qend", "loss_year_bad", "trans_year_bad",
        "trans_before_loss_qtr", "missing_incurred", "missing_entity"]
    events = x.groupby("event_id", sort=False).agg(
        **{col: (col, "first") for col in EVENT + ["iso_peril", "base_group", "catastrophe"]},
        loss_date=("date_of_loss", "min"), opening=("opening_qtr", "min"),
        first_trans=("trans_qtr", "min"), last_trans=("trans_qtr", "max"),
        final_incurred=("loss_incurred", "sum"), financial_rows=("loss_incurred", "size"),
        **{flag: (flag, "max") for flag in row_flags},
    ).reset_index().merge(claim_meta, on=CLAIM, validate="many_to_one")
    # Groupby.first skips nulls; the explicit missing flags keep those events
    # out of comparisons requiring a complete date/key.
    events["crossline_target_key"] = events.duplicated(EVENT[1:], keep=False)
    events["multi_entity_claim"] = events["entities"].gt(1)
    events["loss_conflict"] = events["claim_loss_dates"].gt(1) | events["claim_accident_years"].gt(1)
    events["opening_conflict"] = events["claim_opening_dates"].gt(1)
    events["iso_conflict"] = events["claim_iso_labels"].gt(1)
    events["opening_before_loss_qtr"] = events["opening"].lt(quarter_end(events["loss_date"]))
    events["opening_after_first_trans"] = events["opening"].gt(events["first_trans"])
    events["opening_later_year"] = events["opening"].dt.year.gt(events["loss_date"].dt.year)
    events["opening_same_loss_qtr"] = events["opening"].eq(quarter_end(events["loss_date"]))
    events["final_positive"] = events["final_incurred"].gt(0)
    events["final_zero"] = events["final_incurred"].eq(0)
    events["final_negative"] = events["final_incurred"].lt(0)
    events["final_status"] = "zero"
    events.loc[events["final_positive"], "final_status"] = "positive"
    events.loc[events["final_negative"], "final_status"] = "negative"
    events["old_loss"] = events["a_year"].lt(ARCHIVE_FULL_START).fillna(False)
    events["loss_usable"] = ~events[["loss_missing", "loss_year_bad", "loss_conflict",
        "iso_conflict", "missing_entity", "crossline_target_key"]].any(axis=1)
    events["opening_usable"] = ~events[["opening_missing", "opening_not_qend",
        "opening_conflict"]].any(axis=1)
    events["transaction_usable"] = ~events[["trans_missing", "trans_not_qend",
        "trans_year_bad", "missing_incurred"]].any(axis=1)
    event_flags = row_flags + ["multi_entity_claim", "crossline_target_key", "loss_conflict",
        "opening_conflict", "iso_conflict", "opening_before_loss_qtr", "opening_after_first_trans",
        "opening_later_year", "opening_same_loss_qtr", "final_positive", "final_zero",
        "final_negative", "old_loss", "loss_usable", "opening_usable", "transaction_usable"]
    date_qa = summarize(events, ["business_line", "base_group", "iso_peril", "catastrophe", "a_year", "final_status"],
        event_flags, {"financial_rows": ("financial_rows", "sum"),
        "net_incurred": ("final_incurred", "sum"), "min_loss_date": ("loss_date", "min"),
        "max_loss_date": ("loss_date", "max"), "min_opening": ("opening", "min"),
        "max_opening": ("opening", "max")})

    # Policy-year population is the existing history scaffold, NOT the theft
    # model population. No policy form, exposure, or target filters are added.
    policy = policy[KEYS + ["year", "business_line"]].copy()
    for col in KEYS:
        policy[col] = policy[col].astype("string").str.strip()
    policy["year"] = pd.to_numeric(policy["year"], errors="raise").astype(int)
    policy["business_line"] = policy["business_line"].replace(LINES)
    duplicate_scaffold = int(policy.duplicated(KEYS + ["year"], keep=False).sum())
    missing_scaffold = int((policy[KEYS].isna().any(axis=1) | policy[KEYS].eq("").any(axis=1)).sum())
    unknown_line = int((~policy["business_line"].isin(LINES.values())).sum())
    if duplicate_scaffold or missing_scaffold or unknown_line:
        raise ValueError(f"Scaffold audit blocked: duplicate rows={duplicate_scaffold}, "
                         f"missing keys={missing_scaffold}, unknown lines={unknown_line}")
    annual_tx = x.groupby(["event_id", "c_year"], dropna=False)["loss_incurred"].sum().reset_index()
    totals = []
    impacts = []
    for year in YEARS:
        print(f"Auditing Jan 1, {year}", flush=True)
        T = pd.Timestamp(year, 1, 1)
        start = pd.Timestamp(year - 5, 1, 1)
        prior = events.loc[events["loss_usable"] & events["loss_date"].lt(T) &
                           events["base_group"].ne("outside_six_groups")].copy()
        # Valid transaction quarter/year pairs make c_year < year equivalent
        # to trans_qtr < Jan 1. Invalid timing is excluded from the matched
        # financial comparison, not silently interpreted as zero.
        tx_prior = annual_tx.loc[annual_tx["c_year"].lt(year).fillna(False)]
        cumulative = tx_prior.groupby("event_id")["loss_incurred"].sum()
        prior["has_prior_transaction"] = prior["event_id"].isin(cumulative.index)
        prior["asof_incurred"] = prior["event_id"].map(cumulative).fillna(0)
        prior["loss_only"] = prior["final_positive"]
        prior["opening_unknown"] = prior["loss_only"] & ~prior["opening_usable"]
        prior["reported_late"] = prior["loss_only"] & prior["opening_usable"] & prior["opening"].ge(T)
        prior["reported"] = prior["loss_only"] & prior["opening_usable"] & prior["opening"].lt(T)
        known = prior["opening_usable"] & prior["opening"].lt(T) & prior["transaction_usable"]
        prior["financial_final"] = known & prior["final_positive"]
        prior["financial_asof"] = known & prior["asof_incurred"].gt(0)
        prior["financial_unknown"] = prior["reported"] & ~prior["transaction_usable"]
        prior["final_only"] = prior["financial_final"] & ~prior["financial_asof"]
        prior["asof_only"] = prior["financial_asof"] & ~prior["financial_final"]
        prior["final_only_no_prior_tx"] = prior["final_only"] & ~prior["has_prior_transaction"]
        prior["old_financial_final"] = prior["financial_final"] & prior["old_loss"]
        prior["old_financial_asof"] = prior["financial_asof"] & prior["old_loss"]
        prior["old_final_only"] = prior["final_only"] & prior["old_loss"]
        prior["old_asof_only"] = prior["asof_only"] & prior["old_loss"]
        prior["five_year"] = prior["loss_date"].ge(start)
        scaffold = policy.loc[policy["year"].eq(year), KEYS + ["business_line"]]
        line_rows = scaffold["business_line"].value_counts()
        prior = prior.merge(scaffold.assign(on_scaffold=True), on=KEYS + ["business_line"],
                            how="left", validate="many_to_one")
        prior["on_scaffold"] = prior["on_scaffold"].eq(True)
        scenarios = ["loss_only", "reported", "financial_final", "financial_asof"]
        metrics = scenarios + ["opening_unknown", "reported_late", "financial_unknown",
                   "final_only", "asof_only", "final_only_no_prior_tx", "old_financial_final",
                   "old_financial_asof", "old_final_only", "old_asof_only"]
        for line in LINES.values():
            for group in dict.fromkeys(BASE.values()):
                group_rows = prior.loc[prior["business_line"].eq(line) & prior["base_group"].eq(group)]
                for cat in ["All", "No", "Yes"]:
                    g = group_rows if cat == "All" else group_rows.loc[group_rows["catastrophe"].eq(cat)]
                    m = g.loc[g["on_scaffold"]].copy()
                    info = {"year": year, "business_line": line, "base_group": group, "catastrophe": cat,
                            "scaffold_rows": int(line_rows.get(line, 0))}
                    totals.append({**info, "prior_events_all": len(g), "prior_events_matched": len(m),
                        **{f"{col}_all_events": int(g[col].sum()) for col in metrics},
                        **{f"{col}_matched_events": int(m[col].sum()) for col in metrics}})
                    # Count/recency impact at the actual policy-building-year
                    # grain, with zeros/missing for absent history. Only keys
                    # with at least one prior event need materialization.
                    for col in scenarios:
                        m[f"{col}_5yr"] = m[col] & m["five_year"]
                        m[f"{col}_latest"] = m["loss_date"].where(m[col])
                    a = m.groupby(KEYS).agg(**{
                        name: (name, "max" if name.endswith("_latest") else "sum")
                        for col in scenarios for name in [col, f"{col}_5yr", f"{col}_latest"]})
                    result = {**info, **{f"{col}_properties": int(a[col].gt(0).sum()) for col in scenarios}}
                    for left, right, label in [("loss_only", "reported", "report_gate"),
                                                ("financial_final", "financial_asof", "financial_gate")]:
                        count_diff = a[left].ne(a[right])
                        five_diff = a[f"{left}_5yr"].ne(a[f"{right}_5yr"])
                        ldate, rdate = a[f"{left}_latest"], a[f"{right}_latest"]
                        rec_diff = ldate.ne(rdate) & (ldate.notna() | rdate.notna())
                        result.update({f"{label}_lifetime_changed": int(count_diff.sum()),
                            f"{label}_5yr_changed": int(five_diff.sum()),
                            f"{label}_recency_changed": int(rec_diff.sum()),
                            f"{label}_any_feature_changed": int((count_diff | five_diff | rec_diff).sum()),
                            f"{label}_history_removed": int((a[left].gt(0) & a[right].eq(0)).sum()),
                            f"{label}_history_added": int((a[left].eq(0) & a[right].gt(0)).sum())})
                    impacts.append(result)
    grain = pd.DataFrame([{
        "financial_rows": len(x), "classifier_claims": len(claim_meta), "claim_building_year_events": len(events),
        "claim_numbers_shared_across_lines": int(crossline.gt(1).sum()),
        "claims_multiple_entities": int(claim_meta["entities"].gt(1).sum()),
        "claims_date_conflict": int(claim_meta["claim_date_conflict"].sum()),
        "crossline_target_key_events": int(events["crossline_target_key"].sum()),
        "events_missing_entity": int(events["missing_entity"].sum()),
        "scaffold_rows": len(policy), "scaffold_duplicate_rows": duplicate_scaffold,
        "scaffold_missing_keys": missing_scaffold, "scaffold_unknown_lines": unknown_line,
        "min_loss_date": x["date_of_loss"].min(), "max_loss_date": x["date_of_loss"].max(),
        "min_trans_qtr": x["trans_qtr"].min(), "max_trans_qtr": x["trans_qtr"].max(),
        "min_opening_qtr": x["opening_qtr"].min(), "max_opening_qtr": x["opening_qtr"].max(),
    }])
    return {"grain": grain, "date_qa": date_qa, "transaction_qa": transaction,
            "reference_events": pd.DataFrame(totals), "property_year_impact": pd.DataFrame(impacts)}


def source_evidence():
    """Return selected local target logic, not engine/password functions."""
    targets = {
        "scripts/01_build_claims_tables.py": {"PERIL_CONFIGS", "build_one_peril", "run"},
        "tasks/task_claims_tables.py": {"_DEPENDENCIES", "_PRODUCTS", "task_claims_tables"},
        "src/claims/common.py": {"SUM_COLS", "FIRST_COLS", "BASE_OUTPUT_COLS", "build_peril_claims",
            "aggregate_to_claim_level", "filter_claims_by_iso_peril", "apply_catastrophe_filter",
            "aggregate_to_policy_building_year", "align_output_columns"},
    }
    sections = []
    for relative, names in targets.items():
        text = (ROOT / relative).read_text(encoding="utf-8-sig")
        sections.append(f"\n--- {relative} ---")
        if relative.startswith("tasks/"):
            sections.append(text)
            continue
        for node in ast.parse(text).body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                match = node.name in names
            elif isinstance(node, ast.Assign):
                match = any(isinstance(t, ast.Name) and t.id in names for t in node.targets)
            else:
                match = False
            if match:
                sections.append(ast.get_source_segment(text, node))
    for relative in ["sql/HO_Loss_v4_peril_loss_2025_unit_level.sql", "sql/DF_Loss_v2_unit_level.sql"]:
        text = (ROOT / relative).read_text(encoding="utf-8-sig")
        sections.append(f"\n--- {relative}: timing/financial expressions ---")
        lines = text.splitlines()
        selected = set()
        for i, line in enumerate(lines):
            if any(term in line.lower() for term in ["first_modified", "opening_qtr", "trans_qtr", "loss_reserve) loss_incurred", "experience_period", "extract(year from dl.trans_date)", "extract(year from cl.date_of_loss)", "from clmuser.claim_info"]):
                selected.update(range(max(0, i-3), i+1))
        sections.extend(f"{i+1}: {lines[i]}" for i in sorted(selected))
    for relative in ["src/claims/classification.py", "src/claims/_iso_replay.py", *targets]:
        sections.append(f"SHA256 {relative}: {hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()}")
    return "\n\n".join(sections)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    evidence = source_evidence()
    # Reuse the existing local runner's engine/password handling.
    spec = importlib.util.spec_from_file_location("claims_tables_runner", ROOT / "scripts/01_build_claims_tables.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    engine = runner.create_actuarial_engine()
    try:
        raw = common.load_peril_loss_unit(engine)
        # Inspect accessible source-column definitions; comments may be absent
        # and do not by themselves establish first-availability semantics.
        try:
            metadata = pd.read_sql("""
                SELECT c.column_name, c.data_type, c.nullable, m.comments
                FROM all_tab_columns c
                LEFT JOIN all_col_comments m
                  ON m.owner=c.owner AND m.table_name=c.table_name AND m.column_name=c.column_name
                WHERE c.owner='CLMUSER' AND c.table_name='CLAIM_INFO'
                  AND (c.data_type='DATE' OR c.data_type LIKE 'TIMESTAMP%'
                       OR REGEXP_LIKE(c.column_name, 'REPORT|NOTIF|OPEN|CREAT|FIRST_MODIFIED|ENTERED'))
                ORDER BY c.column_id
            """, engine)
            if metadata.empty:
                metadata = pd.DataFrame({"status": ["No visible CLAIM_INFO date/availability metadata"]})
        except SQLAlchemyError:
            metadata = pd.DataFrame({"status": ["Source metadata query unavailable; verify in Oracle"]})
    finally:
        engine.dispose()
    policy = pd.read_csv(Path(LOCAL_DATA_ROOT) / "final" / "policy_year.csv",
                         usecols=KEYS + ["year", "business_line"], low_memory=False)
    tables = build_audit(raw, policy)
    tables["source_date_metadata"] = metadata
    evidence = f"Audit run: {datetime.now().isoformat(timespec='seconds')}\n" + evidence
    # One aggregate-only archive. No claim numbers, policy identifiers,
    # descriptions, credentials, or source financial rows are exported.
    paths = []
    for name, table in tables.items():
        path = OUT / f"{name}.txt"
        table.to_csv(path, index=False)
        paths.append(path)
    path = OUT / "local_source_evidence.txt"
    path.write_text(evidence, encoding="utf-8")
    paths.append(path)
    archive = OUT / "claim_history_temporal_audit.tar"
    with tarfile.open(archive, "w") as tar:
        for path in paths:
            tar.add(path, arcname=path.name)
    print(f"Return this archive: {archive}")


if __name__ == "__main__":
    main()
