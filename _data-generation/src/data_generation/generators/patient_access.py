"""Generates raw.patient_access__registration.

Grain: one row per registration/check-in event. References every core
dimension by its natural key only (patient_id, facility_id, ...) - never a
surrogate key - so this file never needs to change if core.py's dimension
generators are later upgraded to real SCD2 history (see scd2.py's
docstring for why that split is what makes the upgrade safe).

The two named problems for this domain (learning/data-problems.md)
are injected here without an answer-key column:
  - "Wrong insurance captured at check-in" is just payer_id_captured
    disagreeing with reality sometimes - nothing marks which rows these
    are; that's eligibility_verification's job, once it exists.
  - "Duplicate/mismatched patient records" lives in core.py's patient
    generation (a small fraction of patient_id rows are near-duplicates
    of another row). This file never learns which ones - it only uses
    core.py's in-memory duplicate-pair map to make
    demographic_match_confidence_score realistically imperfect, and that
    map is never written to any CSV or raw table.
"""

from __future__ import annotations

import argparse
from datetime import datetime

import duckdb
import numpy as np
import pandas as pd

from data_generation import io_utils
from data_generation.generators import core

# === Configuration ===
DEFAULT_SEED = 20261101
TRANSACTION_WINDOW_START = datetime(2023, 11, 1)
TRANSACTION_WINDOW_END = datetime(2026, 11, 1)

N_REGISTRATIONS = 68_000

CHANNEL_WEIGHTS = {"walk_in": 0.20, "phone": 0.25, "online_portal": 0.30, "referral": 0.25}
SCHEDULED_RATE = 0.65  # share of registrations that are pre-scheduled, not same-day walk-in
SCHEDULED_PROVIDER_KNOWN_RATE = 0.80  # of scheduled registrations, how many name a provider
FIN_CLEARANCE_RATE_SCHEDULED = 0.85
FIN_CLEARANCE_RATE_WALK_IN = 0.40
SELF_PAY_RATE = 0.09

# Payer mix by payer_type, applied to insured (non-self-pay) registrations.
INSURED_PAYER_TYPE_WEIGHTS = {
    "commercial": 0.50,
    "medicare": 0.18,
    "medicare_advantage": 0.10,
    "medicaid": 0.14,
    "medicaid_mco": 0.06,
    "workers_comp": 0.02,
}

CHANNEL_CODE_MAP = {"walk_in": "WI", "phone": "PH", "online_portal": "OP", "referral": "RF"}
TYPE_CODE_MAP = {"new_patient": "NEW", "returning_patient": "RTN"}

RAW_RENAME = {
    "registration_id": "REG_ID",
    "patient_id": "PT_ID",
    "facility_id": "FAC_ID",
    "department_id": "DEPT_ID",
    "scheduled_provider_id": "SCHED_PROV_ID",
    "payer_id_captured": "PAYER_ID_CAP",
    "payer_subscriber_id_captured": "SUBSCRIBER_ID_CAP",
    "linked_visit_id": "LINKED_VISIT_ID",
    "registration_timestamp_utc": "REG_TS",
    "registration_channel": "REG_CHANNEL_CD",
    "registration_type": "REG_TYPE_CD",
    "is_scheduled_flag": "SCHED_IND",
    "scheduled_visit_date": "SCHED_VISIT_DT",
    "financial_clearance_completed_flag": "FIN_CLR_IND",
    "estimated_patient_responsibility_amount": "EST_PT_RESP_AMT",
    "is_self_pay_flag": "SELF_PAY_IND",
    "demographic_match_confidence_score": "DUP_MATCH_SCORE",
}


def _sample_patient_ids(rng: np.random.Generator, patients_df: pd.DataFrame, n: int) -> np.ndarray:
    """Sample patient_ids with a realistic heavy-tailed visit frequency.

    Most patients register once or twice; a few register many times.
    """
    weights = rng.gamma(shape=1.5, scale=1.0, size=len(patients_df))
    weights = weights / weights.sum()
    return rng.choice(patients_df["patient_id"].to_numpy(), size=n, p=weights)


def _sample_payer_assignment(
    rng: np.random.Generator, payers_df: pd.DataFrame, n: int
) -> tuple[np.ndarray, np.ndarray]:
    """Decide self-pay vs. insured, then sample a payer_id for the insured rows.

    Returns:
        (is_self_pay_flag array, payer_id_captured array - "PAY09" for self-pay rows).
    """
    is_self_pay = rng.random(n) < SELF_PAY_RATE
    self_pay_id = payers_df.loc[payers_df["payer_type"] == "self_pay", "payer_id"].iloc[0]

    insured_payers = payers_df[payers_df["payer_type"] != "self_pay"]
    type_weights = (
        insured_payers["payer_type"].map(INSURED_PAYER_TYPE_WEIGHTS).to_numpy(dtype=float)
    )
    # Split each payer_type's weight evenly across however many payer_id rows share that type.
    type_counts = insured_payers["payer_type"].map(insured_payers["payer_type"].value_counts())
    row_weights = type_weights / type_counts.to_numpy()
    row_weights = row_weights / row_weights.sum()

    sampled_insured = rng.choice(insured_payers["payer_id"].to_numpy(), size=n, p=row_weights)
    payer_id_captured = np.where(is_self_pay, self_pay_id, sampled_insured)
    return is_self_pay, payer_id_captured


def _sample_demographic_match_scores(
    rng: np.random.Generator, patient_ids: np.ndarray, duplicate_patient_ids: set[str]
) -> np.ndarray:
    """Draw a deliberately imperfect automated-match score per registration.

    Registrations involving a patient_id that's part of a near-duplicate
    pair (per core.py's in-memory, never-persisted mapping) draw from a
    distribution centered higher - but with wide enough spread that some
    still come back low (a missed match). Everyone else draws from a
    distribution centered low, with a long tail (an occasional false
    positive). No row is ever marked as to which case it is.
    """
    n = len(patient_ids)
    is_duplicate_involved = np.array([pid in duplicate_patient_ids for pid in patient_ids])
    elevated = rng.beta(4, 3, size=n)
    baseline = rng.beta(1.2, 6, size=n)
    return np.where(is_duplicate_involved, elevated, baseline).round(4)


def _generate_registrations(
    rng: np.random.Generator,
    patients_df: pd.DataFrame,
    departments_df: pd.DataFrame,
    providers_df: pd.DataFrame,
    payers_df: pd.DataFrame,
    duplicate_patient_ids: set[str],
) -> pd.DataFrame:
    """Build the registration event rows."""
    n = N_REGISTRATIONS

    patient_ids = _sample_patient_ids(rng, patients_df, n)
    dept_rows = departments_df.sample(n=n, replace=True, random_state=rng.integers(0, 2**32 - 1))
    facility_ids = dept_rows["facility_id"].to_numpy()
    department_ids = dept_rows["department_id"].to_numpy()
    department_types = dept_rows["department_type"].to_numpy()

    is_scheduled = rng.random(n) < SCHEDULED_RATE
    channels = rng.choice(list(CHANNEL_WEIGHTS.keys()), size=n, p=list(CHANNEL_WEIGHTS.values()))

    reg_offsets_days = rng.integers(
        0, (TRANSACTION_WINDOW_END - TRANSACTION_WINDOW_START).days, size=n
    )
    reg_timestamps = (
        pd.Timestamp(TRANSACTION_WINDOW_START)
        + pd.to_timedelta(reg_offsets_days, unit="D")
        + pd.to_timedelta(rng.integers(0, 86_400, size=n), unit="s")
    )

    scheduled_visit_lead_days = rng.integers(1, 31, size=n)
    scheduled_visit_dates = pd.Series(reg_timestamps).dt.normalize() + pd.to_timedelta(
        scheduled_visit_lead_days, unit="D"
    )
    scheduled_visit_dates = scheduled_visit_dates.where(is_scheduled)

    provider_known = is_scheduled & (rng.random(n) < SCHEDULED_PROVIDER_KNOWN_RATE)
    providers_by_specialty = {
        specialty: group["provider_id"].to_numpy()
        for specialty, group in providers_df.groupby("specialty")
    }
    specialty_by_dept_type = core.SPECIALTY_BY_DEPARTMENT_TYPE
    scheduled_provider_ids = np.full(n, None, dtype=object)
    for i in range(n):
        if provider_known[i]:
            candidates = providers_by_specialty.get(specialty_by_dept_type[department_types[i]])
            if candidates is not None and len(candidates) > 0:
                scheduled_provider_ids[i] = rng.choice(candidates)

    is_self_pay, payer_id_captured = _sample_payer_assignment(rng, payers_df, n)
    subscriber_ids = np.where(
        is_self_pay,
        None,
        [f"SUB{s:08d}" for s in rng.integers(0, 10**8, size=n)],
    )

    fin_clearance_prob = np.where(
        is_scheduled, FIN_CLEARANCE_RATE_SCHEDULED, FIN_CLEARANCE_RATE_WALK_IN
    )
    fin_clearance_done = rng.random(n) < fin_clearance_prob
    est_resp_amount = np.where(
        fin_clearance_done, rng.lognormal(mean=4.5, sigma=1.0, size=n).round(2), np.nan
    )

    match_scores = _sample_demographic_match_scores(rng, patient_ids, duplicate_patient_ids)

    df = pd.DataFrame(
        {
            "registration_id": [f"REG{i:07d}" for i in range(1, n + 1)],
            "patient_id": patient_ids,
            "facility_id": facility_ids,
            "department_id": department_ids,
            "scheduled_provider_id": scheduled_provider_ids,
            "payer_id_captured": payer_id_captured,
            "payer_subscriber_id_captured": subscriber_ids,
            "linked_visit_id": pd.Series([pd.NA] * n, dtype="object"),
            "registration_timestamp_utc": reg_timestamps,
            "registration_channel": channels,
            "is_scheduled_flag": is_scheduled,
            "scheduled_visit_date": scheduled_visit_dates,
            "financial_clearance_completed_flag": fin_clearance_done,
            "estimated_patient_responsibility_amount": est_resp_amount,
            "is_self_pay_flag": is_self_pay,
            "demographic_match_confidence_score": match_scores,
        }
    )

    # registration_type is derived, not sampled: a patient's earliest
    # registration in this run is "new", everything after is "returning".
    first_reg_time = df.groupby("patient_id")["registration_timestamp_utc"].transform("min")
    df["registration_type"] = np.where(
        df["registration_timestamp_utc"] == first_reg_time, "new_patient", "returning_patient"
    )
    return df


def _finalize_raw(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the raw-export conventions: coded values, Y/N booleans, source-flavored names."""
    out = df.copy()
    out["registration_channel"] = out["registration_channel"].map(CHANNEL_CODE_MAP)
    out["registration_type"] = out["registration_type"].map(TYPE_CODE_MAP)
    for col in ["is_scheduled_flag", "financial_clearance_completed_flag", "is_self_pay_flag"]:
        out[col] = io_utils.bool_to_yn(out[col])
    return out.rename(columns=RAW_RENAME)


# === Entry point ===
def generate(
    con: duckdb.DuckDBPyConnection,
    rng: np.random.Generator,
    core_dims: dict[str, pd.DataFrame],
    duplicate_patient_ids: set[str],
) -> pd.DataFrame:
    """Generate, finalize, and load raw.patient_access__registration.

    Args:
        con: An open connection to the DuckDB file to load.
        rng: A seeded random generator, shared across the whole run.
        core_dims: The dict returned by generators.core.generate() -
            needs "patient", "department", "provider", "payer".
        duplicate_patient_ids: patient_ids that are part of a near-duplicate
            pair, per generators.core's in-memory mapping. Used only to
            shape demographic_match_confidence_score - never written out.

    Returns:
        The clean (pre-rename) registrations dataframe.
    """
    registrations = _generate_registrations(
        rng,
        core_dims["patient"],
        core_dims["department"],
        core_dims["provider"],
        core_dims["payer"],
        duplicate_patient_ids,
    )
    io_utils.write_csv_and_load_raw(
        _finalize_raw(registrations), "patient_access", "registration", con
    )
    return registrations


def main(
    con: duckdb.DuckDBPyConnection,
    core_dims: dict[str, pd.DataFrame],
    duplicate_patient_ids: set[str],
    seed: int = DEFAULT_SEED,
) -> pd.DataFrame:
    """Generate patient_access against an already-open connection and core's output."""
    rng = np.random.default_rng(seed + 1)  # offset from core's seed so the two don't correlate
    return generate(con, rng, core_dims, duplicate_patient_ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate patient_access mock data.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--db-path", default=str(io_utils.DATABASE_PATH))
    args = parser.parse_args()

    connection = io_utils.connect(args.db_path)
    try:
        core_rng = np.random.default_rng(args.seed)
        dims, dup_ids = core.generate(connection, core_rng)
        main(connection, dims, dup_ids, seed=args.seed)
    finally:
        connection.close()
