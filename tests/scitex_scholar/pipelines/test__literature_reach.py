"""The search says how far the local databases reach."""

import asyncio
import time

import pytest

from scitex_scholar.pipelines._literature_reach import reach_of, read_reach


class _Local:
    def __init__(self, seconds=0.0):
        self.seconds = seconds

    def literature_reach(self):
        time.sleep(self.seconds)
        return {"newest_publication": "2025-11", "updated": None}


def test_each_local_database_tells_its_reach():
    # Arrange
    engines = {"CrossRefLocal": _Local(), "PubMed": object()}
    # Act
    reach = asyncio.run(reach_of(engines))
    # Assert
    assert reach == {
        "CrossRefLocal": {"newest_publication": "2025-11", "updated": None}
    }


def test_a_database_that_does_not_answer_is_shown_as_unknown():
    # Arrange
    engines = {"CrossRefLocal": _Local(seconds=2)}
    # Act
    reach = asyncio.run(reach_of(engines, seconds=0.1))
    # Assert
    assert reach == {"CrossRefLocal": {"newest_publication": None, "updated": None}}


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ({"works": 5, "status": "ok"}, (None, None)),
        ({"last_sync_date": "2026-11-30", "release": "r1"}, (None, "2026-11-30")),
        ({"release": "2026-10-28"}, (None, "2026-10-28")),
        ({"newest_publication": "2026-11"}, ("2026-11", None)),
    ],
)
def test_read_reach_takes_only_reported_dates(status, expected):
    # Arrange
    # Act
    reach = read_reach(status)
    # Assert
    assert (reach["newest_publication"], reach["updated"]) == expected
