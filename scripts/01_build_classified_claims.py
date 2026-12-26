"""Extract and classify the complete Oracle claims snapshot once.

Run from the project root:
    python scripts/01_build_classified_claims.py

Both claims-table and history runners consume this local intermediate.
"""

from pathlib import Path
from datetime import datetime
import argparse
import getpass
import hashlib
import os
import sys

import pandas as pd
from sqlalchemy import create_engine


DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCAL_DATA_ROOT = Path(
    r"C:\Users\checkman\Documents\projects\peril_combined\data"
)


def get_oracle_password() -> str:
    password = os.getenv("ORACLE_PASSWORD")

    if password:
        return password

    return getpass.getpass("Oracle password: ")

def create_actuarial_engine(password: str | None = None):
    if password is None:
        password = get_oracle_password()

    return create_engine(
        f"oracle+oracledb://checkman:{password}"
        "@rhporadw01.ciginsurance.com:53759/?service_name=actuaria_prod",
        arraysize=10000,
    )


def run(
    project_root=DEFAULT_PROJECT_ROOT,
    local_data_root=DEFAULT_LOCAL_DATA_ROOT,
    claims_engine=None,
) -> Path:
    project_root = Path(project_root)
    local_data_root = Path(local_data_root)

    if str(project_root) not in sys.path:
        sys.path.append(str(project_root))

    from src.claims import common as claims_common
    from src.claims.classification import classify_claims

    output_path = local_data_root / claims_common.CLASSIFIED_CLAIMS_RELATIVE_PATH
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(".tmp.parquet")

    print(f"Starting shared claims extraction: {datetime.now().isoformat(timespec='seconds')}")
    created_engine = claims_engine is None
    if created_engine:
        claims_engine = create_actuarial_engine()

    try:
        df_peril_loss = claims_common.load_peril_loss_unit(claims_engine)
    finally:
        if created_engine:
            claims_engine.dispose()

    df_classified = classify_claims(df_peril_loss)

    # Verify the actual same-snapshot data handed to both consumers. Do not
    # publish a new snapshot if serialization changes the frame.
    try:
        df_classified.to_parquet(temp_path, index=False)
        pd.testing.assert_frame_equal(
            df_classified,
            pd.read_parquet(temp_path),
            check_dtype=True,
            check_exact=True,
        )
        with temp_path.open("rb") as file:
            snapshot_sha256 = hashlib.file_digest(file, "sha256").hexdigest()
        temp_path.replace(output_path)
    finally:
        temp_path.unlink(missing_ok=True)

    print(f"Classified rows: {len(df_classified):,}; columns: {len(df_classified.columns)}")
    print("Same-snapshot Parquet round-trip: PASS")
    print(f"Snapshot SHA256: {snapshot_sha256}")
    print(f"Saved classified claims: {output_path}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", default=str(DEFAULT_PROJECT_ROOT))
    parser.add_argument("--local-data-root", default=str(DEFAULT_LOCAL_DATA_ROOT))
    args = parser.parse_args()
    run(project_root=args.project_root, local_data_root=args.local_data_root)
