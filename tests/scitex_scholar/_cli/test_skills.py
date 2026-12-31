"""``dev skills install --force`` replaces a folder only when the new one is there."""

import pytest
from click.testing import CliRunner

from scitex_scholar._cli.skills import _skills_dir, skills_install


def _install(target, *options):
    return CliRunner().invoke(skills_install, ["--target", str(target), *options])


@pytest.fixture
def old(tmp_path):
    folder = tmp_path / "skills" / "scitex-scholar"
    folder.mkdir(parents=True)
    (folder / "old.md").write_text("old")
    return folder


@pytest.mark.parametrize("way", ["--copy", "--symlink"])
def test_with_force_the_skills_are_replaced(old, way):
    # Arrange
    new = sorted(path.name for path in _skills_dir().iterdir())
    # Act
    _install(old, "--force", way)
    # Assert
    assert sorted(path.name for path in old.iterdir()) == new


@pytest.mark.parametrize("way", ["--copy", "--symlink"])
def test_nothing_else_is_left_beside_the_skills(old, way):
    # Arrange
    parent = old.parent
    # Act
    _install(old, "--force", way)
    # Assert
    assert [path.name for path in parent.iterdir()] == ["scitex-scholar"]


@pytest.mark.parametrize("way", ["--copy", "--symlink"])
def test_the_old_skills_stay_when_the_new_ones_cannot_be_made(old, way):
    # Arrange
    old.parent.chmod(0o555)
    # Act
    _install(old, "--force", way)
    old.parent.chmod(0o755)
    # Assert
    assert (old / "old.md").is_file()


# EOF
