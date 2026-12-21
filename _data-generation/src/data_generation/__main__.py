"""Orchestrates every domain's mock-data generator, in lifecycle order.

Usage: ``uv run python -m data_generation``

Currently: core, patient_access and eligibility_verification. The other
lifecycle steps in docs/proposal.md have no generator yet.
"""

from __future__ import annotations

import argparse

import duckdb

from data_generation import io_utils
from data_generation.generators import core, eligibility_verification, patient_access

DEFAULT_SEED = 20261101


def main(con: duckdb.DuckDBPyConnection, seed: int = DEFAULT_SEED) -> None:
    """Run every domain's generator against an already-open connection, in order.

    Args:
        con: An open connection to the DuckDB file to load.
        seed: Fixed by default, for reproducible output. Pass a different
            value (or randomize it, via the --seed CLI flag below) to get
            a fresh dataset.
    """
    print(f"[data_generation] seed={seed}")

    print("[data_generation] generating core dimensions...")
    core_dims, duplicate_patient_ids = core.main(con, seed=seed)
    print(
        f"[data_generation]   patient: {len(core_dims['patient']):,} rows "
        f"({len(duplicate_patient_ids)} involved in a near-duplicate pair)"
    )
    print(f"[data_generation]   facility: {len(core_dims['facility']):,} rows")
    print(f"[data_generation]   department: {len(core_dims['department']):,} rows")
    print(f"[data_generation]   provider: {len(core_dims['provider']):,} rows")
    print(f"[data_generation]   payer: {len(core_dims['payer']):,} rows")

    print("[data_generation] generating patient_access...")
    registrations = patient_access.main(con, core_dims, duplicate_patient_ids, seed=seed)
    print(f"[data_generation]   registration: {len(registrations):,} rows")

    print("[data_generation] generating eligibility_verification...")
    checks = eligibility_verification.main(con, registrations, core_dims["payer"], seed=seed)
    print(f"[data_generation]   check: {len(checks):,} rows")

    print("[data_generation] done.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run every domain's mock-data generator.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--db-path", default=str(io_utils.DATABASE_PATH))
    args = parser.parse_args()

    connection = io_utils.connect(args.db_path)
    try:
        main(connection, seed=args.seed)
    finally:
        connection.close()
