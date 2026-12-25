"""A clash of keys gives the second paper a new one."""

from __future__ import annotations

import pytest

from scitex_scholar.storage._bibtex._entries import free_key


@pytest.mark.parametrize(
    "count, expected", [(0, "Roe2020"), (1, "Roe2020b"), (25, "Roe2020z"), (26, "Roe2020aa")]
)
def test_the_first_free_key_is_taken(count, expected):
    # Arrange
    used = {}
    for _ in range(count):
        used[free_key("Roe2020", used).lower()] = True
    # Act
    key = free_key("Roe2020", used)
    # Assert
    assert key == expected


# EOF
