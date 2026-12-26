"""
Build peril claims input tables.

This script creates data/final/claims_<peril>.csv for every peril in
    src/config.py, unless --perils selects a subset.

Run from the project root:
    python scripts/01_build_claims_tables.py --output-mode local

Run only one peril:
    python scripts/01_build_claims_tables.py --output-mode local --perils fire

Output modes:
    local
        Save to DEFAULT_LOCAL_DATA_ROOT / "final"

    local_and_network
        Save locally, then copy to PROJECT_ROOT / "data" / "final"

    network
        Save directly to PROJECT_ROOT / "data" / "final"

Notes:
    - Run scripts/01_build_classified_claims.py first, or use pytask.
    - Reads the local shared classified Parquet snapshot in every output mode.
"""

from pathlib import Path
import argparse
import shutil
import sys
from datetime import datetime

import pandas as pd


DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCAL_DATA_ROOT = Path(r"C:\Users\checkman\Documents\projects\peril_combined\data")

if str(DEFAULT_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(DEFAULT_PROJECT_ROOT))

from src.config import PERIL_CONFIGS


VALID_OUTPUT_MODES = {
    "local",
    "local_and_network",
    "network",
}


def get_output_dirs(project_root, local_data_root, output_mode):
    project_root = Path(project_root)
    local_data_root = Path(local_data_root)

    if output_mode not in VALID_OUTPUT_MODES:
        raise ValueError(f"Invalid output_mode: {output_mode}")

    network_output_dir = project_root / "data" / "final"

    if output_mode in ["local", "local_and_network"]:
        main_output_dir = local_data_root / "final"
    else:
        main_output_dir = network_output_dir

    return main_output_dir, network_output_dir


def copy_outputs_to_network(saved_files, network_output_dir):
    network_output_dir.mkdir(parents=True, exist_ok=True)

    for file_path in saved_files:
        file_path = Path(file_path)
        shutil.copy2(file_path, network_output_dir / file_path.name)


def build_one_peril(df_peril_loss, config):
    from src.claims import common as claims_common

    df_claims = claims_common.build_peril_claims(
        df_peril_loss,
        iso_peril_group=config["peril_model_label"],
        iso_perils=config["iso_perils_included"],
    )

    df_claims = claims_common.apply_catastrophe_filter(
        df_claims,
        exclude_catastrophe=config["exclude_catastrophe"],
    )

    df_claims = claims_common.aggregate_to_policy_building_year(df_claims)
    
    df_claims = claims_common.align_output_columns(df_claims)

    return df_claims


def run(
    project_root=DEFAULT_PROJECT_ROOT,
    local_data_root=DEFAULT_LOCAL_DATA_ROOT,
    output_mode="local",
    perils=None,
) -> list[Path]:
    project_root = Path(project_root)
    local_data_root = Path(local_data_root)

    if str(project_root) not in sys.path:
        sys.path.append(str(project_root))

    from src.claims import common as claims_common

    if perils is None:
        perils = list(PERIL_CONFIGS.keys())

    unknown_perils = [peril for peril in perils if peril not in PERIL_CONFIGS]
    if unknown_perils:
        raise ValueError("Unknown perils: " + ", ".join(unknown_perils))

    print(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
        "Starting build_claims_tables.py"
    )

    main_output_dir, network_output_dir = get_output_dirs(
        project_root=project_root,
        local_data_root=local_data_root,
        output_mode=output_mode,
    )

    main_output_dir.mkdir(parents=True, exist_ok=True)

    snapshot_path = local_data_root / claims_common.CLASSIFIED_CLAIMS_RELATIVE_PATH
    print(f"Loading shared classified claims: {snapshot_path}")
    df_peril_loss = pd.read_parquet(snapshot_path)
    saved_files = []

    for peril in perils:
        config = PERIL_CONFIGS[peril]

        print(f"Building {peril} claims...")
        df_claims = build_one_peril(
            df_peril_loss=df_peril_loss,
            config=config,
        )

        output_path = main_output_dir / f"claims_{peril}.csv"
        df_claims.to_csv(output_path, index=False)
        saved_files.append(output_path)

        print(f"Saved {peril} claims to: {output_path}")

    if output_mode == "local_and_network":
        copy_outputs_to_network(
            saved_files=saved_files,
            network_output_dir=network_output_dir,
        )
        print(f"Copied outputs to: {network_output_dir}")

    print(f"Output mode: {output_mode}")

    print(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
        "Finished build_claims_tables.py"
    )

    return saved_files


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--project-root",
        default=str(DEFAULT_PROJECT_ROOT),
        help="Project root folder.",
    )

    parser.add_argument(
        "--local-data-root",
        default=str(DEFAULT_LOCAL_DATA_ROOT),
        help="Local data root. The script writes to local_data_root/final.",
    )

    parser.add_argument(
        "--output-mode",
        default="local",
        choices=sorted(VALID_OUTPUT_MODES),
        help="Where to save outputs.",
    )

    parser.add_argument(
        "--perils",
        nargs="+",
        default=list(PERIL_CONFIGS.keys()),
        choices=sorted(PERIL_CONFIGS.keys()),
        help="Perils to build.",
    )

    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    run(
        project_root=args.project_root,
        local_data_root=args.local_data_root,
        output_mode=args.output_mode,
        perils=args.perils,
    )
