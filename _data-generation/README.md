# Data generation

Python that generates fictional revenue cycle data. It imitates exports from real systems, with
their abbreviated column names and coded values; it is not an analytical model. The patients,
providers, facilities and commercial payers are invented.

The generated data is committed, so you can use it without running anything.

| Output | Holds |
|---|---|
| `data/landing/<source>/<table>.csv` | One CSV file per table |
| `data/rcm.duckdb` | The same tables, in the `raw` schema as `<source>__<table>` |

Opening the database needs DuckDB 2.0 or later; `uv sync` installs a version that works.

## What is in it

| Source | Tables | Covers |
|---|---|---|
| [`core`](docs/core.md) | patient, facility, department, provider, payer | Reference data the other sources point to |
| [`patient_access`](docs/patient-access.md) | registration | Registrations from 2023-11-01 to 2026-10-31 |
| [`eligibility_verification`](docs/eligibility-verification.md) | check | Insurance checks made for those registrations |

These are the first steps of the [revenue cycle](../docs/proposal.md#the-revenue-cycle). The
later steps, from prior authorization to write-offs, have no data yet.

## How the tables join

| From | Column | To |
|---|---|---|
| `core__department` | `FAC_ID` | `core__facility` |
| `patient_access__registration` | `PT_ID` | `core__patient` |
| `patient_access__registration` | `FAC_ID` | `core__facility` |
| `patient_access__registration` | `DEPT_ID` | `core__department` |
| `patient_access__registration` | `SCHED_PROV_ID` | `core__provider.PROV_ID` |
| `patient_access__registration` | `PAYER_ID_CAP` | `core__payer.PAYER_ID` |
| `eligibility_verification__check` | `REG_ID` | `patient_access__registration` |
| `eligibility_verification__check` | `PT_ID` | `core__patient` |
| `eligibility_verification__check` | `PAYER_ID_CHKD` | `core__payer.PAYER_ID` |

## Run it

```sh
uv run python -m data_generation
```

This replaces the CSV files and tables in a few seconds. `--seed` gives a different data set and
`--db-path` writes elsewhere, with the CSV files in a `landing/` folder beside the database. The
same code, seed and package versions give the same CSV files. The database file can differ
between runs even when its contents do not.

## Change it

Each source has a module in [`generators/`](src/data_generation/generators), with its sizes and
rates at the top. After a change:

1. Run the generator and commit the new data with the code.
2. Update the source's page in [`docs/`](docs). A test fails when its columns, types or row
   counts differ from the data.

To add a source, write its module, call it from
[`__main__.py`](src/data_generation/__main__.py) after the sources it depends on, and add a page
to `docs/`.
