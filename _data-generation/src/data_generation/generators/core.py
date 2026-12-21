"""Generates the five shared core dimensions.

Patient, facility, department, provider and payer.

Every dimension here gets exactly one SCD2 version today
(scd2.stamp_scd2_versions(..., change_events=None) - see that module's
docstring for how real history gets added later without touching this
file's callers).

All patient names and addresses are drawn from an obviously-fictional word
list, never a realistic-name generator.
"""

from __future__ import annotations

import argparse
from datetime import datetime

import duckdb
import numpy as np
import pandas as pd

from data_generation import io_utils
from data_generation.scd2 import stamp_scd2_versions

# === Configuration ===
DEFAULT_SEED = 20261101
DIMENSION_HISTORY_START = datetime(2021, 11, 1)

N_PATIENTS = 25_000
N_PROVIDERS = 150
# Share of patients who accidentally get a second, near-duplicate
# patient_id (the "duplicate/mismatched patient records" problem,
# see learning/data-problems.md). Which pairs are duplicates is tracked only
# in memory during generation (see _generate_patients below) and is
# never written to any CSV or raw table.
DUPLICATE_PATIENT_RATE = 0.03

# Obviously-fictional names: a mix of whimsical invented names and literal
# placeholder names, so nothing here could be mistaken for a real person.
FIRST_NAMES = [
    "Juniper",
    "Clementine",
    "Baxter",
    "Marigold",
    "Thistle",
    "Sunny",
    "River",
    "Echo",
    "Bramble",
    "Pepper",
    "Sage",
    "Wren",
    "Hollis",
    "Clove",
    "Fennel",
    "Lumen",
    "Cobalt",
    "Ember",
    "Quill",
    "Birch",
    "Zephyr",
    "Nutmeg",
    "Basil",
    "Saffron",
    "Hazel",
    "Fig",
    "Plum",
    "Cricket",
    "Sparrow",
    "Pumpkin",
    "Test",
    "Sample",
    "Demo",
    "Mock",
    "Placeholder",
    "Example",
    "Dummy",
    "Prototype",
    "Draft",
    "Trial",
]
LAST_NAMES = [
    "Thistlewood",
    "Honeycutt",
    "Fairweather",
    "Winterbourne",
    "Pepperidge",
    "Oakhollow",
    "Brambleberry",
    "Mossington",
    "Featherstone",
    "Larkspur",
    "Nightshade",
    "Wildflower",
    "Huckleberry",
    "Moonwhistle",
    "Stonebrook",
    "Cloverfield",
    "Sparrowgrass",
    "Doe",
    "Sample",
    "Testerson",
    "Mockridge",
    "Exampleton",
    "Placeholderton",
    "Fictionworth",
    "Dummybrook",
    "Prototype",
    "Draftwood",
    "Trialwick",
]
STREET_NAMES = [
    "Fictional Ln",
    "Placeholder Ave",
    "Imaginary Blvd",
    "Make-Believe Dr",
    "Synthetic St",
    "Pretend Pkwy",
    "Notreal Rd",
    "Mockdata Way",
]

FACILITIES = [
    {
        "facility_id": "FAC001",
        "facility_name": "Rivertown General Hospital",
        "facility_type": "hospital",
        "state": "OH",
        "city": "Rivertown",
    },
    {
        "facility_id": "FAC002",
        "facility_name": "Lakeside Springs Clinic",
        "facility_type": "clinic",
        "state": "OH",
        "city": "Lakeside Springs",
    },
    {
        "facility_id": "FAC003",
        "facility_name": "Maple Hollow Medical Center",
        "facility_type": "hospital",
        "state": "PA",
        "city": "Maple Hollow",
    },
    {
        "facility_id": "FAC004",
        "facility_name": "Brightwater Ambulatory Surgery Center",
        "facility_type": "ambulatory_surgery_center",
        "state": "TX",
        "city": "Brightwater",
    },
]

# (department_type code, department_name) offered at each facility type.
DEPARTMENTS_BY_FACILITY_TYPE = {
    "hospital": [
        ("ED", "Emergency"),
        ("PC", "Primary Care"),
        ("RAD", "Radiology"),
        ("SURG", "Surgery"),
        ("CARD", "Cardiology"),
        ("ORTHO", "Orthopedics"),
    ],
    "clinic": [
        ("PC", "Primary Care"),
        ("RAD", "Radiology"),
        ("CARD", "Cardiology"),
        ("ORTHO", "Orthopedics"),
    ],
    "ambulatory_surgery_center": [
        ("SURG", "Surgery"),
        ("ORTHO", "Orthopedics"),
        ("RAD", "Radiology"),
    ],
}

SPECIALTY_BY_DEPARTMENT_TYPE = {
    "ED": "Emergency Medicine",
    "PC": "Family Medicine",
    "RAD": "Diagnostic Radiology",
    "SURG": "General Surgery",
    "CARD": "Cardiology",
    "ORTHO": "Orthopedic Surgery",
}

PAYERS = [
    {"payer_id": "PAY01", "payer_name": "Alder Health Partners", "payer_type": "commercial"},
    {"payer_id": "PAY02", "payer_name": "Brightpath Insurance Co", "payer_type": "commercial"},
    {"payer_id": "PAY03", "payer_name": "Clearwater Mutual", "payer_type": "commercial"},
    {"payer_id": "PAY04", "payer_name": "Driftwood Assurance", "payer_type": "commercial"},
    {"payer_id": "PAY05", "payer_name": "Medicare", "payer_type": "medicare"},
    {
        "payer_id": "PAY06",
        "payer_name": "Medicare Advantage - Alder Health Partners",
        "payer_type": "medicare_advantage",
    },
    {"payer_id": "PAY07", "payer_name": "Medicaid", "payer_type": "medicaid"},
    {
        "payer_id": "PAY08",
        "payer_name": "Medicaid MCO - Brightpath Insurance Co",
        "payer_type": "medicaid_mco",
    },
    {"payer_id": "PAY09", "payer_name": "Self-Pay", "payer_type": "self_pay"},
    {"payer_id": "PAY10", "payer_name": "Workers' Comp - State Fund", "payer_type": "workers_comp"},
]

# Raw column names, source-system-flavored on purpose: cleaning them up is
# part of the modeling work.
PATIENT_RENAME = {
    "patient_id": "PT_ID",
    "first_name": "PT_FNAME",
    "last_name": "PT_LNAME",
    "date_of_birth": "DOB",
    "administrative_sex": "SEX_CD",
    "race": "RACE_CD",
    "ethnicity": "ETHNICITY_CD",
    "preferred_language": "LANG_CD",
    "address_line1": "ADDR_1",
    "city": "CITY",
    "state": "ST",
    "zip": "ZIP_CD",
    "phone": "PHONE_NBR",
    "email": "EMAIL_ADDR",
    "ssn_last4": "SSN_LAST4",
    "effective_date": "REC_EFF_DT",
    "end_date": "REC_END_DT",
    "is_current_flag": "CUR_REC_IND",
}
FACILITY_RENAME = {
    "facility_id": "FAC_ID",
    "facility_name": "FAC_NM",
    "facility_type": "FAC_TYPE_CD",
    "state": "ST",
    "effective_date": "REC_EFF_DT",
    "end_date": "REC_END_DT",
    "is_current_flag": "CUR_REC_IND",
}
DEPARTMENT_RENAME = {
    "department_id": "DEPT_ID",
    "department_name": "DEPT_NM",
    "department_type": "DEPT_TYPE_CD",
    "facility_id": "FAC_ID",
    "effective_date": "REC_EFF_DT",
    "end_date": "REC_END_DT",
    "is_current_flag": "CUR_REC_IND",
}
PROVIDER_RENAME = {
    "provider_id": "PROV_ID",
    "npi": "NPI",
    "provider_name": "PROV_NM",
    "specialty": "SPECIALTY_CD",
    "effective_date": "REC_EFF_DT",
    "end_date": "REC_END_DT",
    "is_current_flag": "CUR_REC_IND",
}
PAYER_RENAME = {
    "payer_id": "PAYER_ID",
    "payer_name": "PAYER_NM",
    "payer_type": "PAYER_TYPE_CD",
    "effective_date": "REC_EFF_DT",
    "end_date": "REC_END_DT",
    "is_current_flag": "CUR_REC_IND",
}


# === Dimension generators ===
def _generate_base_patients(rng: np.random.Generator, n: int, id_offset: int = 0) -> pd.DataFrame:
    """Build n distinct patient attribute rows, before SCD2 versioning."""
    patient_ids = [f"PT{i:06d}" for i in range(id_offset + 1, id_offset + n + 1)]
    dob_start = pd.Timestamp("1930-01-01")
    dob_days_range = (pd.Timestamp("2023-01-01") - dob_start).days
    area = rng.integers(200, 999, size=n)
    line = rng.integers(1000, 9999, size=n)
    # Pick one facility's region per patient so city/state stay a real pair
    # (not independently sampled, which previously produced nonsense
    # combinations like "Maple Hollow, TX" instead of "Maple Hollow, PA").
    home_facility_idx = rng.integers(0, len(FACILITIES), size=n)
    home_cities = [FACILITIES[i]["city"] for i in home_facility_idx]
    home_states = [FACILITIES[i]["state"] for i in home_facility_idx]

    return pd.DataFrame(
        {
            "patient_id": patient_ids,
            "first_name": rng.choice(FIRST_NAMES, size=n),
            "last_name": rng.choice(LAST_NAMES, size=n),
            "date_of_birth": dob_start
            + pd.to_timedelta(rng.integers(0, dob_days_range, size=n), unit="D"),
            "administrative_sex": rng.choice(["M", "F", "U"], size=n, p=[0.48, 0.48, 0.04]),
            "race": rng.choice(
                [
                    "White",
                    "Black or African American",
                    "Asian",
                    "American Indian or Alaska Native",
                    "Native Hawaiian or Other Pacific Islander",
                    "Unknown",
                ],
                size=n,
            ),
            "ethnicity": rng.choice(
                ["Hispanic or Latino", "Not Hispanic or Latino", "Unknown"],
                size=n,
                p=[0.18, 0.74, 0.08],
            ),
            "preferred_language": rng.choice(
                ["English", "Spanish", "Mandarin", "Vietnamese", "Unknown"],
                size=n,
                p=[0.78, 0.12, 0.03, 0.02, 0.05],
            ),
            "address_line1": [
                f"{num} {street}"
                for num, street in zip(
                    rng.integers(100, 9999, size=n), rng.choice(STREET_NAMES, size=n), strict=True
                )
            ],
            "city": home_cities,
            "state": home_states,
            "zip": [f"{z:05d}" for z in rng.integers(10000, 99999, size=n)],
            "phone": [
                f"555-{area_code}-{line_num}"
                for area_code, line_num in zip(area, line, strict=True)
            ],
            "email": [
                f"{fn.lower()}.{ln.lower()}{i}@example-patient.test"
                for i, (fn, ln) in enumerate(
                    zip(
                        rng.choice(FIRST_NAMES, size=n), rng.choice(LAST_NAMES, size=n), strict=True
                    )
                )
            ],
            "ssn_last4": [f"{s:04d}" for s in rng.integers(0, 9999, size=n)],
        }
    )


def _perturb_patient(row: pd.Series, rng: np.random.Generator) -> dict[str, object]:
    """Build a near-duplicate of a patient row with exactly one field changed.

    Models the realistic failure mode behind a duplicate record: the new
    row is wrong in one plausible way (a different surname spelling, a
    transposed birth date, a new address, a new phone number) - not
    wrong in every field, which is what makes it hard to catch.
    """
    perturbed = row.to_dict()
    field = rng.choice(["last_name", "date_of_birth", "address_line1", "phone"])
    if field == "last_name":
        perturbed["last_name"] = rng.choice(LAST_NAMES)
    elif field == "date_of_birth":
        perturbed["date_of_birth"] = row["date_of_birth"] + pd.Timedelta(
            days=int(rng.integers(1, 5))
        )
    elif field == "address_line1":
        perturbed["address_line1"] = f"{rng.integers(100, 9999)} {rng.choice(STREET_NAMES)}"
    elif field == "phone":
        perturbed["phone"] = f"555-{rng.integers(200, 999)}-{rng.integers(1000, 9999)}"
    return perturbed


def _generate_patients(rng: np.random.Generator) -> tuple[pd.DataFrame, set[str]]:
    """Build every patient attribute row, including the injected duplicates.

    Returns:
        (all patient rows, the set of patient_ids on either side of a
        near-duplicate pair). The second value is for this module's own
        use in building a believable demographic_match_confidence_score
        downstream in patient_access.py - it is never persisted anywhere.
    """
    base = _generate_base_patients(rng, N_PATIENTS)
    n_duplicates = round(N_PATIENTS * DUPLICATE_PATIENT_RATE)
    source_positions = rng.choice(len(base), size=n_duplicates, replace=False)

    duplicate_rows = []
    duplicate_patient_ids: set[str] = set()
    for offset, position in enumerate(source_positions):
        original = base.iloc[position]
        new_id = f"PT{N_PATIENTS + offset + 1:06d}"
        duplicate = _perturb_patient(original, rng)
        duplicate["patient_id"] = new_id
        duplicate_rows.append(duplicate)
        duplicate_patient_ids.add(new_id)
        duplicate_patient_ids.add(original["patient_id"])

    all_patients = pd.concat([base, pd.DataFrame(duplicate_rows)], ignore_index=True)
    return all_patients, duplicate_patient_ids


def _generate_facilities() -> pd.DataFrame:
    """Build the facility rows, before SCD2 versioning. Fixed, not random."""
    return pd.DataFrame(
        [
            {
                "facility_id": f["facility_id"],
                "facility_name": f["facility_name"],
                "facility_type": f["facility_type"],
                "state": f["state"],
            }
            for f in FACILITIES
        ]
    )


def _generate_departments() -> pd.DataFrame:
    """Build the department rows, before SCD2 versioning. One set per facility."""
    rows = []
    for facility in FACILITIES:
        for dept_type_cd, dept_name in DEPARTMENTS_BY_FACILITY_TYPE[facility["facility_type"]]:
            rows.append(
                {
                    "department_id": f"{facility['facility_id']}-{dept_type_cd}",
                    "department_name": dept_name,
                    "department_type": dept_type_cd,
                    "facility_id": facility["facility_id"],
                }
            )
    return pd.DataFrame(rows)


def _generate_providers(rng: np.random.Generator, departments_df: pd.DataFrame) -> pd.DataFrame:
    """Build the provider rows, before SCD2 versioning. Spread across departments."""
    n = N_PROVIDERS
    assigned_departments = departments_df.sample(
        n=n, replace=True, random_state=rng.integers(0, 2**32 - 1)
    )
    npi_suffix = rng.integers(0, 10**9, size=n)

    return pd.DataFrame(
        {
            "provider_id": [f"PRV{i:04d}" for i in range(1, n + 1)],
            "npi": [f"1{s:09d}" for s in npi_suffix],
            "provider_name": [
                f"Dr. {fn} {ln}"
                for fn, ln in zip(
                    rng.choice(FIRST_NAMES, size=n), rng.choice(LAST_NAMES, size=n), strict=True
                )
            ],
            "specialty": [
                SPECIALTY_BY_DEPARTMENT_TYPE[dept_type]
                for dept_type in assigned_departments["department_type"].to_numpy()
            ],
        }
    )


def _generate_payers() -> pd.DataFrame:
    """Build the payer rows, before SCD2 versioning. Fixed, not random."""
    return pd.DataFrame(PAYERS)


def _finalize_raw(df: pd.DataFrame, rename_map: dict[str, str]) -> pd.DataFrame:
    """Apply the shared raw-export conventions: Y/N booleans, source-flavored names."""
    out = df.copy()
    out["is_current_flag"] = io_utils.bool_to_yn(out["is_current_flag"])
    return out.rename(columns=rename_map)


# === Entry point ===
def generate(
    con: duckdb.DuckDBPyConnection, rng: np.random.Generator
) -> tuple[dict[str, pd.DataFrame], set[str]]:
    """Generate, version, and load all five core dimensions.

    Args:
        con: An open connection to the DuckDB file to load.
        rng: A seeded random generator, shared across the whole run so
            output is reproducible.

    Returns:
        A tuple of:
          - A mapping of entity name -> its clean (pre-rename) dataframe,
            so other domains' generators can sample natural keys (e.g. a
            patient_id to register) without re-reading the raw CSV.
          - The set of patient_ids on either side of a near-duplicate
            pair, for patient_access.py's use only (never persisted).
    """
    patient_attrs, duplicate_patient_ids = _generate_patients(rng)
    patients = stamp_scd2_versions(patient_attrs, "patient_id", DIMENSION_HISTORY_START)
    facilities = stamp_scd2_versions(_generate_facilities(), "facility_id", DIMENSION_HISTORY_START)
    departments = stamp_scd2_versions(
        _generate_departments(), "department_id", DIMENSION_HISTORY_START
    )
    providers = stamp_scd2_versions(
        _generate_providers(rng, departments), "provider_id", DIMENSION_HISTORY_START
    )
    payers = stamp_scd2_versions(_generate_payers(), "payer_id", DIMENSION_HISTORY_START)

    io_utils.write_csv_and_load_raw(_finalize_raw(patients, PATIENT_RENAME), "core", "patient", con)
    io_utils.write_csv_and_load_raw(
        _finalize_raw(facilities, FACILITY_RENAME), "core", "facility", con
    )
    io_utils.write_csv_and_load_raw(
        _finalize_raw(departments, DEPARTMENT_RENAME), "core", "department", con
    )
    io_utils.write_csv_and_load_raw(
        _finalize_raw(providers, PROVIDER_RENAME), "core", "provider", con
    )
    io_utils.write_csv_and_load_raw(_finalize_raw(payers, PAYER_RENAME), "core", "payer", con)

    dims = {
        "patient": patients,
        "facility": facilities,
        "department": departments,
        "provider": providers,
        "payer": payers,
    }
    return dims, duplicate_patient_ids


def main(
    con: duckdb.DuckDBPyConnection, seed: int = DEFAULT_SEED
) -> tuple[dict[str, pd.DataFrame], set[str]]:
    """Generate every core dimension against an already-open connection."""
    rng = np.random.default_rng(seed)
    return generate(con, rng)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate core dimension mock data.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--db-path", default=str(io_utils.DATABASE_PATH))
    args = parser.parse_args()

    connection = io_utils.connect(args.db_path)
    try:
        main(connection, seed=args.seed)
    finally:
        connection.close()
