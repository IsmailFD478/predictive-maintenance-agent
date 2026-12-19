"""Resume a real replay source without repeating committed readouts."""

import pandas as pd
import pytest

from scania.replay import missing_readouts


class ExistingReadouts:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, query):
        assert query == "SELECT vehicle_id, time_step FROM scania_readouts"
        return self

    def fetchall(self):
        return self.rows


def test_resume_replays_only_missing_readouts_in_source_order():
    source = pd.DataFrame(
        [(1, 1.0, 10), (1, 2.0, 20), (2, 1.0, 30)],
        columns=["vehicle_id", "time_step", "sensor"],
    )
    pending = missing_readouts(ExistingReadouts([(1, 1.0), (2, 1.0)]), source)
    assert pending[["vehicle_id", "time_step", "sensor"]].values.tolist() == [[1, 2.0, 20]]
    assert missing_readouts(ExistingReadouts([(1, 1.0), (1, 2.0), (2, 1.0)]), source).empty


def test_resume_refuses_unexpected_or_duplicate_history():
    source = pd.DataFrame([(1, 1.0)], columns=["vehicle_id", "time_step"])
    with pytest.raises(RuntimeError, match="outside"):
        missing_readouts(ExistingReadouts([(2, 1.0)]), source)
    with pytest.raises(RuntimeError, match="duplicate"):
        missing_readouts(ExistingReadouts([(1, 1.0), (1, 1.0)]), source)
