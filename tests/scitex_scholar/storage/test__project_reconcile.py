"""``library refresh`` rewrites the project list in the records of the papers."""

import json
import signal
import subprocess
import sys

_RECONCILE_UNTIL_KILLED = """
import resource, signal, sys
from scitex_scholar.storage._project_reconcile import reconcile_projects

# The system ends the program when a file it writes grows beyond the limit
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
resource.setrlimit(resource.RLIMIT_FSIZE, (5_000, 5_000))
reconcile_projects(sys.argv[1])
"""


def test_a_refresh_that_is_killed_leaves_the_record_as_it_was(tmp_path):
    # Arrange
    record = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    record.parent.mkdir(parents=True)
    stored = {"metadata": {"basic": {"abstract": "z" * 20_000}}, "container": {}}
    record.write_text(json.dumps(stored))
    (tmp_path / "p1").mkdir()
    (tmp_path / "p1" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    command = [sys.executable, "-c", _RECONCILE_UNTIL_KILLED, str(tmp_path)]
    # Act
    ended = subprocess.run(command, capture_output=True).returncode
    # Assert
    assert (ended, json.loads(record.read_text())) == (-signal.SIGXFSZ, stored)
