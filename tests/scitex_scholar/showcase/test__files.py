"""The lock of one library: who waits, who is refused, and for how long."""

import pytest

from scitex_scholar.showcase._files import LOCK_WAIT_SECONDS, locked


def test_a_second_job_is_refused_once_its_wait_is_over(tmp_path):
    # Arrange
    second = locked(tmp_path, wait=0.05)
    # Act
    with locked(tmp_path):
        # Assert
        with pytest.raises(TimeoutError, match="still owns the library lock"):
            second.__enter__()


def test_the_lock_is_free_again_after_the_first_job(tmp_path):
    # Arrange
    with locked(tmp_path):
        pass
    # Act
    with locked(tmp_path, wait=0) as taken:
        # Assert
        assert taken is None


def test_the_usual_wait_outlasts_a_busy_disk():
    # Arrange
    too_short = 10  # seconds; a job on a busy disk needed longer (2026-12-24)
    # Act
    usual = LOCK_WAIT_SECONDS
    # Assert
    assert usual > too_short
