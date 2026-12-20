"""Generates raw.eligibility_verification__check.

Per real payer eligibility checks (the X12 270 request / 271 response
transaction set): before or at time of service, a provider asks a payer
"is this patient covered, and what will they owe?"

One check is generated per insured (non-self-pay) patient_access
registration, at a configurable rate - not every registration gets
checked, which is itself realistic. Self-pay registrations never get a
check; there is no payer to verify.

Neither named problem for this domain gets an answer-key column:
  - "Misread plan code -> wrong payer billed" shows up as
    plan_code_submitted sometimes disagreeing with plan_code_returned -
    nothing marks which rows these are.
  - "Stale eligibility check (coverage lapsed by date of service)" shows
    up as some ACTIVE checks carrying a near-term coverage_termination_date
    - whether that termination date fell before the actual visit/claim is
    only knowable once a later domain (visit, claim_response) exists to
    compare against. This generator doesn't know the answer either.
"""

from __future__ import annotations

import argparse

import duckdb
import numpy as np
import pandas as pd

from data_generation import io_utils
from data_generation.generators import core, patient_access

# === Configuration ===
DEFAULT_SEED = 20261101

# Share of insured registrations that actually get an eligibility check -
# some fall through the cracks, which is realistic on its own.
CHECK_PERFORMED_RATE = 0.88

CHECK_METHOD_WEIGHTS = {"realtime_api": 0.55, "edi_270_271": 0.35, "manual_phone": 0.10}
COVERAGE_STATUS_WEIGHTS = {"active": 0.82, "inactive": 0.10, "not_found": 0.05, "pending": 0.03}

# Of ACTIVE checks, the share that come back with a termination date
# already on file, shortly after the check - a live coverage-lapse risk
# the check itself can't flag as a problem, since it's accurate as of the
# check (see module docstring).
ACTIVE_WITH_UPCOMING_TERM_RATE = 0.15

# Of ACTIVE checks, the share where the payer's returned plan code
# disagrees with what was submitted (the "misread plan code" problem).
PLAN_CODE_MISMATCH_RATE = 0.06

PLAN_CODES_BY_PAYER_TYPE = {
    "commercial": ["PPO-STD", "PPO-PLUS", "HMO-GOLD", "HMO-SILVER", "EPO-BASIC"],
    "medicare": ["PART-A-B", "PART-A-B-SUPP"],
    "medicare_advantage": ["MA-HMO", "MA-PPO"],
    "medicaid": ["MCD-STD"],
    "medicaid_mco": ["MCD-MCO-STD"],
    "workers_comp": ["WC-STD"],
}

CHECK_METHOD_CODE_MAP = {"realtime_api": "RT", "edi_270_271": "EDI", "manual_phone": "PH"}
COVERAGE_STATUS_CODE_MAP = {
    "active": "ACT",
    "inactive": "INA",
    "not_found": "NF",
    "pending": "PEND",
}

RAW_RENAME = {
    "eligibility_check_id": "ELIG_CHECK_ID",
    "patient_id": "PT_ID",
    "registration_id": "REG_ID",
    "payer_id_checked": "PAYER_ID_CHKD",
    "plan_code_submitted": "PLAN_CD_SUB",
    "plan_code_returned": "PLAN_CD_RET",
    "check_timestamp_utc": "CHECK_TS",
    "check_method": "CHECK_METHOD_CD",
    "coverage_status": "COV_STAT_CD",
    "coverage_effective_date": "COV_EFF_DT",
    "coverage_termination_date": "COV_TERM_DT",
    "copay_amount": "COPAY_AMT",
    "deductible_remaining_amount": "DED_REM_AMT",
}


def _pick_check_timestamp(rng: np.random.Generator, registration: pd.Series) -> pd.Timestamp:
    """Pick when the check happened: before a scheduled visit, or same-day for a walk-in."""
    reg_ts = registration["registration_timestamp_utc"]
    if registration["is_scheduled_flag"] and pd.notna(registration["scheduled_visit_date"]):
        max_lead_days = max((registration["scheduled_visit_date"] - reg_ts).days, 0)
        offset_days = int(rng.integers(0, max_lead_days + 1))
        return reg_ts + pd.Timedelta(days=offset_days, hours=int(rng.integers(0, 8)))
    return reg_ts + pd.Timedelta(minutes=int(rng.integers(0, 60)))


def _pick_plan_codes(rng: np.random.Generator, payer_type: str) -> tuple[str | None, str | None]:
    """Pick (submitted, returned) plan codes for a payer type, with an occasional mismatch."""
    options = PLAN_CODES_BY_PAYER_TYPE.get(payer_type)
    if not options:
        return None, None
    submitted = rng.choice(options)
    if len(options) > 1 and rng.random() < PLAN_CODE_MISMATCH_RATE:
        alternatives = [opt for opt in options if opt != submitted]
        returned = rng.choice(alternatives)
    else:
        returned = submitted
    return submitted, returned


def _generate_checks(
    rng: np.random.Generator, registrations_df: pd.DataFrame, payers_df: pd.DataFrame
) -> pd.DataFrame:
    """Build the eligibility-check rows, one per insured registration that gets checked."""
    insured = registrations_df[~registrations_df["is_self_pay_flag"]].reset_index(drop=True)
    performed = insured[rng.random(len(insured)) < CHECK_PERFORMED_RATE].reset_index(drop=True)
    n = len(performed)

    payer_type_by_id = payers_df.set_index("payer_id")["payer_type"]

    check_ts = [_pick_check_timestamp(rng, row) for _, row in performed.iterrows()]
    coverage_status = rng.choice(
        list(COVERAGE_STATUS_WEIGHTS.keys()), size=n, p=list(COVERAGE_STATUS_WEIGHTS.values())
    )
    check_method = rng.choice(
        list(CHECK_METHOD_WEIGHTS.keys()), size=n, p=list(CHECK_METHOD_WEIGHTS.values())
    )

    plan_submitted: list[str | None] = []
    plan_returned: list[str | None] = []
    coverage_eff_date: list[pd.Timestamp | None] = []
    coverage_term_date: list[pd.Timestamp | None] = []
    copay_amount: list[float | None] = []
    deductible_remaining: list[float | None] = []

    for i in range(n):
        payer_type = payer_type_by_id.get(performed.loc[i, "payer_id_captured"])
        submitted, returned = _pick_plan_codes(rng, payer_type)
        status = coverage_status[i]
        plan_submitted.append(submitted)
        # A payer that can't find the patient (not_found) or hasn't finished
        # processing (pending) can't confirm a plan back - only active/
        # inactive responses mean the payer actually matched a plan.
        plan_returned.append(returned if status in ("active", "inactive") else None)

        ts = check_ts[i]
        if status == "active":
            coverage_eff_date.append(ts - pd.Timedelta(days=int(rng.integers(30, 400))))
            if rng.random() < ACTIVE_WITH_UPCOMING_TERM_RATE:
                coverage_term_date.append(ts + pd.Timedelta(days=int(rng.integers(5, 61))))
            else:
                coverage_term_date.append(pd.NaT)
            copay_amount.append(round(float(rng.uniform(0, 75)), 2))
            deductible_remaining.append(round(float(rng.uniform(0, 5000)), 2))
        elif status == "inactive":
            term = ts - pd.Timedelta(days=int(rng.integers(1, 180)))
            coverage_term_date.append(term)
            coverage_eff_date.append(term - pd.Timedelta(days=int(rng.integers(30, 400))))
            copay_amount.append(np.nan)
            deductible_remaining.append(np.nan)
        else:  # not_found or pending - no coverage detail available
            coverage_eff_date.append(pd.NaT)
            coverage_term_date.append(pd.NaT)
            copay_amount.append(np.nan)
            deductible_remaining.append(np.nan)

    return pd.DataFrame(
        {
            "eligibility_check_id": [f"ELC{i:07d}" for i in range(1, n + 1)],
            "patient_id": performed["patient_id"].to_numpy(),
            "registration_id": performed["registration_id"].to_numpy(),
            "payer_id_checked": performed["payer_id_captured"].to_numpy(),
            "plan_code_submitted": plan_submitted,
            "plan_code_returned": plan_returned,
            "check_timestamp_utc": check_ts,
            "check_method": check_method,
            "coverage_status": coverage_status,
            "coverage_effective_date": coverage_eff_date,
            "coverage_termination_date": coverage_term_date,
            "copay_amount": copay_amount,
            "deductible_remaining_amount": deductible_remaining,
        }
    )


def _finalize_raw(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the raw-export conventions: coded values, source-flavored names."""
    out = df.copy()
    out["check_method"] = out["check_method"].map(CHECK_METHOD_CODE_MAP)
    out["coverage_status"] = out["coverage_status"].map(COVERAGE_STATUS_CODE_MAP)
    return out.rename(columns=RAW_RENAME)


# === Entry point ===
def generate(
    con: duckdb.DuckDBPyConnection,
    rng: np.random.Generator,
    registrations_df: pd.DataFrame,
    payers_df: pd.DataFrame,
) -> pd.DataFrame:
    """Generate, finalize, and load raw.eligibility_verification__check.

    Args:
        con: An open connection to the DuckDB file to load.
        rng: A seeded random generator, shared across the whole run.
        registrations_df: patient_access's clean (pre-rename) registrations
            dataframe, as returned by generators.patient_access.generate().
        payers_df: core's clean (pre-rename) payer dataframe, as returned
            by generators.core.generate() - used only to pick a plausible
            plan code per payer type, not persisted as a join anywhere.

    Returns:
        The clean (pre-rename) checks dataframe.
    """
    checks = _generate_checks(rng, registrations_df, payers_df)
    io_utils.write_csv_and_load_raw(_finalize_raw(checks), "eligibility_verification", "check", con)
    return checks


def main(
    con: duckdb.DuckDBPyConnection,
    registrations_df: pd.DataFrame,
    payers_df: pd.DataFrame,
    seed: int = DEFAULT_SEED,
) -> pd.DataFrame:
    """Generate eligibility_verification against an already-open connection."""
    rng = np.random.default_rng(seed + 2)  # offset from core's and patient_access's seeds
    return generate(con, rng, registrations_df, payers_df)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate eligibility_verification mock data.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--db-path", default=str(io_utils.DATABASE_PATH))
    args = parser.parse_args()

    connection = io_utils.connect(args.db_path)
    try:
        core_rng = np.random.default_rng(args.seed)
        dims, dup_ids = core.generate(connection, core_rng)
        registrations = patient_access.main(connection, dims, dup_ids, seed=args.seed)
        main(connection, registrations, dims["payer"], seed=args.seed)
    finally:
        connection.close()
