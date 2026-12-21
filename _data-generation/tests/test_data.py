"""The documentation, the committed data and the generator agree with each other."""

import re
from pathlib import Path

import duckdb
import pytest
from data_generation import io_utils
from data_generation.__main__ import main

DOCS = Path(__file__).parents[1] / "docs"
Tables = dict[str, tuple[int, list[tuple[str, str]]]]


def documented() -> Tables:
    """Read each documented table's row count, column names and types."""
    tables = {}
    for page in DOCS.glob("*.md"):
        for section in re.split(r"^## ", page.read_text(encoding="utf-8"), flags=re.M)[1:]:
            rows = re.search(r"Rows: ([\d,]+)\.", section)
            columns = re.findall(r"^\| `(\w+)` \| (\w+) \|", section, flags=re.M)
            tables[section.split()[0]] = (int(rows[1].replace(",", "")), columns)
    return tables


def loaded(con: duckdb.DuckDBPyConnection) -> Tables:
    """Read the same facts from a database."""
    names = con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'raw'"
    ).fetchall()
    return {
        name: (
            con.execute(f"SELECT count(*) FROM raw.{name}").fetchone()[0],
            [row[:2] for row in con.execute(f"DESCRIBE raw.{name}").fetchall()],
        )
        for (name,) in names
    }


def test_documentation_matches_the_generator(generated: duckdb.DuckDBPyConnection) -> None:
    """Every table and column is documented, in order and with its type."""
    assert documented() == loaded(generated)


def test_committed_database_matches_the_documentation() -> None:
    """Regenerating without committing the data, or the reverse, is caught."""
    with duckdb.connect(str(io_utils.DATABASE_PATH), read_only=True) as con:
        assert loaded(con) == documented()


def test_committed_files_and_database_hold_the_same_rows() -> None:
    """The two committed copies cannot drift apart."""
    with duckdb.connect(str(io_utils.DATABASE_PATH), read_only=True) as con:
        for name in documented():
            csv = io_utils.DATA_ROOT / "landing" / f"{name.replace('__', '/')}.csv"
            source = f"read_csv('{csv.as_posix()}', header=true)"
            for left, right in ((f"raw.{name}", source), (source, f"raw.{name}")):
                query = f"SELECT count(*) FROM (FROM {left} EXCEPT ALL FROM {right})"
                assert con.execute(query).fetchone()[0] == 0, name


def test_the_same_seed_gives_the_same_files(landing: Path, tmp_path: Path) -> None:
    """Two runs write identical CSV files; another seed does not."""
    for seed, same in ((20261101, True), (1, False)):
        con = io_utils.connect(tmp_path / str(seed) / "rcm.duckdb")
        main(con, seed=seed)
        con.close()
        for name in ("core/patient.csv", "patient_access/registration.csv"):
            again = (tmp_path / str(seed) / "landing" / name).read_bytes()
            assert (again == (landing / name).read_bytes()) is same


def test_every_reference_points_to_a_record(generated: duckdb.DuckDBPyConnection) -> None:
    """The documented joins lose no rows."""
    joins = re.findall(
        r"^\| `(\w+)` \| `(\w+)` \| `(\w+)(?:\.(\w+))?` \|",
        (DOCS.parent / "README.md").read_text(encoding="utf-8"),
        flags=re.M,
    )
    assert len(joins) == 9
    for child, column, parent, key in joins:
        query = (
            f"SELECT count(*) FROM raw.{child} WHERE {column} NOT IN "
            f"(SELECT {key or column} FROM raw.{parent})"
        )
        assert generated.execute(query).fetchone()[0] == 0, (child, column)


def test_an_in_memory_database_is_refused() -> None:
    """There would be no folder to write the CSV files beside."""
    with duckdb.connect() as con, pytest.raises(ValueError, match="database file"):
        main(con)
