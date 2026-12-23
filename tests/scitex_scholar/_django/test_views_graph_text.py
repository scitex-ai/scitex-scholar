"""The citation graph shows titles and DOIs as text, in attributes too."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import scitex_scholar

SCRIPT = (
    Path(scitex_scholar.__file__).parent
    / "_django/static/scholar/js/graph/citation-graph.js"
)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_quote_in_a_doi_stays_inside_its_attribute():
    # Arrange: the method as the page has it, run by itself.
    source = SCRIPT.read_text(encoding="utf-8")
    start = source.index("  esc(text) {")
    method = source[start : source.index("\n  }\n", start) + 4]
    run = "const page = {%s}; console.log(JSON.stringify(page.esc(%s)));"
    text = json.dumps("10.1/a\"b'c<d>&e")
    # Act
    shown = subprocess.run(
        ["node", "-e", run % (method, text)], capture_output=True, text=True, check=True
    )
    # Assert
    assert json.loads(shown.stdout) == "10.1/a&quot;b&#39;c&lt;d&gt;&amp;e"


# EOF
