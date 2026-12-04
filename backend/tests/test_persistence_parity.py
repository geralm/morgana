"""Epic 1 Done-when #1, DL-25: the same commands give identical records in CSV and SQLite."""
import asyncio

from app.devtools.parity_scenario import ParityScenario


class TestPersistenceParity:
    def test_csv_and_sqlite_are_identical(self):
        report = asyncio.run(ParityScenario().run())
        assert report["identical"], report["differing_tables"]
        assert report["steps"][-1].startswith("planning agent write: FAIL mode_forbidden")
