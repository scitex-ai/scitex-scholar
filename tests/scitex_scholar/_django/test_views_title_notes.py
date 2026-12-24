"""Every note of the title lookup reaches the page in its language."""

import pytest
from django.utils import translation

from scitex_scholar._django.views import _js_i18n_dict
from scitex_scholar.pipelines import _same_title


@pytest.mark.parametrize(
    "template",
    [
        _same_title.ONE_SOURCE,
        _same_title.EARLIER,
        _same_title.NO_ANSWER,
        _same_title.OUTSIDE,
    ],
)
def test_a_title_note_has_a_japanese_text(template):
    # Arrange
    with translation.override("ja"):
        # Act
        text = str(_js_i18n_dict().get(template, template))
    # Assert
    assert text != template
