"""One full data set shared by the tests, as it takes seconds to make."""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest
from data_generation import io_utils
from data_generation.__main__ import main


@pytest.fixture(scope="session")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Iterator[duckdb.DuckDBPyConnection]:
    """A data set made with the default seed, in a temporary folder."""
    con = io_utils.connect(tmp_path_factory.mktemp("data") / "rcm.duckdb")
    main(con)
    yield con
    con.close()


@pytest.fixture(scope="session")
def landing(generated: duckdb.DuckDBPyConnection) -> Path:
    """The folder holding that data set's CSV files."""
    path = generated.execute("SELECT path FROM duckdb_databases() WHERE NOT internal").fetchone()
    return Path(path[0]).parent / "landing"
