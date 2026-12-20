"""Shared I/O helpers for every domain's mock-data generator.

Writes each generated table to CSV under data/landing/ and loads it, as it
is, into the `raw` schema of data/rcm.duckdb. Cleaning it up is left to
whoever models the data. Used by every generator in generators/, which is
what justifies these being shared functions rather than domain-local code.
"""

from pathlib import Path

import duckdb
import pandas as pd
from analytics_core import find_repo_root

DATA_ROOT = find_repo_root(Path(__file__)) / "data"
DATABASE_PATH = DATA_ROOT / "rcm.duckdb"


def connect(path: str | Path) -> duckdb.DuckDBPyConnection:
    """Open the DuckDB file to load, creating its folder if needed.

    CSVs are written to a landing/ folder beside it.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def _landing_root(con: duckdb.DuckDBPyConnection) -> Path:
    """Return the landing/ folder beside the connection's database file."""
    path = con.execute("SELECT path FROM duckdb_databases() WHERE NOT internal").fetchone()[0]
    if path is None:
        raise ValueError("the generator needs a database file, not an in-memory database")
    return Path(path).parent / "landing"


def write_csv_and_load_raw(
    df: pd.DataFrame,
    domain: str,
    table_name: str,
    con: duckdb.DuckDBPyConnection,
) -> Path:
    """Write a dataframe to CSV and load it into a `raw.<domain>__<table>` table.

    Args:
        df: The rows to write. Column names should already be in their
            final, source-system-flavored raw form (see each generator's
            RENAME_MAP) - this function does not rename anything.
        domain: The domain folder this data belongs to, e.g. "core" or
            "patient_access". Used for both the output path and the raw
            table name.
        table_name: The entity name, e.g. "patient" or "registration".
        con: An open connection to the DuckDB file to load.

    Returns:
        The path the CSV was written to.
    """
    output_dir = _landing_root(con) / domain
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / f"{table_name}.csv"
    # Fixed line endings, so every operating system writes the same bytes.
    df.to_csv(csv_path, index=False, lineterminator="\r\n")

    raw_table = f"raw.{domain}__{table_name}"
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute(
        f"CREATE OR REPLACE TABLE {raw_table} AS "
        f"SELECT * FROM read_csv('{csv_path.as_posix()}', header=true)"
    )
    return csv_path


def bool_to_yn(series: pd.Series) -> pd.Series:
    """Convert a boolean column to the 'Y'/'N' shape a legacy source export uses.

    Args:
        series: A boolean (or nullable boolean) pandas Series.

    Returns:
        The same values as 'Y', 'N', or pandas NA for nulls.
    """
    return series.map({True: "Y", False: "N"})
