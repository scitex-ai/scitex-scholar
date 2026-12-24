"""The release runs its tests on GitHub's machines and builds on our own.

Four conditions belong to that split:

1. the test job gets no secret and can only read the repository;
2. nothing it makes reaches the build or the publication;
3. the publication needs the build, the build needs a test that passed;
4. no build or publish job restores a cache that a test job could have written.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github/workflows"
RELEASE = "pypi-publish-and-github-release-on-tag.yml"
SEALED = (
    "scitex-ai/.github/.github/workflows/leaf-release-sif.yml"
    "@f07514a894088e4e109c26b5a023f3f9868747ab"
)
AUTHORIZED = "needs.admission.outputs.native_authorized == 'true'"


def _jobs(name=RELEASE):
    return yaml.safe_load((WORKFLOWS / name).read_text())["jobs"]


def _suite():
    return _jobs("release-tests.yml")["suite"]


def _uses(job):
    return [step.get("uses", "").split("@")[0] for step in job["steps"]]


# --- the same tests as in the sealed job --------------------------------------


def test_the_release_tests_run_the_unchanged_release_driver():
    # Arrange
    command = _suite()["steps"][-1]["run"]
    # Act
    last_line = command.strip().splitlines()[-1].strip()
    # Assert
    assert last_line == 'bash .github/ci/run-in-sif.sh "$PYTHON_VERSION"'


def test_the_release_tests_cover_every_released_python_on_a_hosted_machine():
    # Arrange
    suite = _suite()
    # Act
    versions = suite["strategy"]["matrix"]["python-version"]
    # Assert
    assert (versions, suite["runs-on"]) == (["3.11", "3.12", "3.13"], "ubuntu-24.04")


def test_the_release_tests_check_out_the_commit_of_the_tag():
    # Arrange
    called = _jobs()["verify"]["with"]["source_commit"]
    # Act
    checkout, verify = _suite()["steps"][:2]
    # Assert
    assert (called, checkout["with"]["ref"], verify["run"]) == (
        "${{ needs.preflight.outputs.source_sha }}",
        "${{ inputs.source_commit }}",
        'test "$(git rev-parse HEAD)" = "$RELEASE_COMMIT"',
    )


def test_every_skipped_test_is_listed_with_its_reason():
    # Arrange
    command = _suite()["steps"][-1]["run"]
    # Act
    listed = "PYTEST_ADDOPTS=-rs" in command
    # Assert
    assert listed


def test_the_release_tests_get_the_postgresql_the_driver_accepts():
    # Arrange
    guard = (ROOT / ".github/ci/with-test-postgres.py").read_text()
    # Act
    image, digest = _suite()["env"]["POSTGRES_IMAGE"].split("@")
    version = image.removeprefix("postgres:").split("-")[0]
    # Assert
    assert (f'"(PostgreSQL)", "{version}"]' in guard, len(digest)) == (True, 71)


# --- 1. no secret, read only ---------------------------------------------------


def test_the_test_job_is_called_with_read_permission_and_without_secrets():
    # Arrange
    job = _jobs()["verify"]
    # Act
    given = (job["uses"], job["permissions"], "secrets" in job)
    # Assert
    assert given == (
        "./.github/workflows/release-tests.yml",
        {"contents": "read"},
        False,
    )


def test_the_test_workflow_can_only_read_and_names_no_secret():
    # Arrange
    text = (WORKFLOWS / "release-tests.yml").read_text()
    # Act
    workflow = yaml.safe_load(text)
    # Assert
    assert (
        workflow["permissions"],
        "permissions" in workflow["jobs"]["suite"],
        "secrets." in text or "github.token" in text,
    ) == ({"contents": "read"}, False, False)


def test_the_checkout_leaves_no_credential_for_the_tests():
    # Arrange
    checkout = _suite()["steps"][0]
    # Act
    persisted = checkout["with"]["persist-credentials"]
    # Assert
    assert persisted is False


# --- 2. nothing flows into the publication -------------------------------------


def test_the_test_workflow_hands_out_no_output():
    # Arrange
    workflow = yaml.safe_load((WORKFLOWS / "release-tests.yml").read_text())
    # Act
    call = workflow.get("on", workflow.get(True))["workflow_call"]
    # Assert
    assert ("outputs" in call, "outputs" in workflow["jobs"]["suite"]) == (False, False)


def test_the_test_workflow_uses_only_actions_that_keep_nothing():
    # Arrange
    suite = _suite()
    # Act
    actions = set(_uses(suite)) - {""}
    # Assert
    assert actions == {
        "actions/checkout",
        "actions/setup-python",
        "astral-sh/setup-uv",
    }


@pytest.mark.parametrize("name", ["build", "publish", "release"])
def test_no_later_job_reads_an_output_of_the_tests(name):
    # Arrange
    job = _jobs()[name]
    # Act
    reads = "needs.verify.outputs" in yaml.safe_dump(job, width=10_000)
    # Assert
    assert not reads


# --- 3. no publication without a build, no build without a passed test ----------


def test_the_build_runs_on_our_own_machines_only_after_a_passed_test():
    # Arrange
    job = _jobs()["build"]
    # Act
    gate = (job["uses"], job["needs"], job["if"])
    # Assert
    assert gate == (
        SEALED,
        ["admission", "preflight", "verify"],
        f"{AUTHORIZED} && needs.verify.result == 'success'",
    )


def test_the_publication_needs_the_build():
    # Arrange
    job = _jobs()["publish"]
    # Act
    gate = (job["needs"], job["if"])
    # Assert
    assert gate == (["admission", "preflight", "build"], AUTHORIZED)


def test_the_github_release_needs_the_publication():
    # Arrange
    job = _jobs()["release"]
    # Act
    gate = (job["needs"], "if" in job)
    # Assert
    assert gate == (["preflight", "build", "publish"], False)


@pytest.mark.parametrize("function", ["always(", "failure(", "cancelled("])
def test_no_release_job_replaces_the_implicit_success_check(function):
    # Arrange
    # GitHub adds `success() &&` to a condition that names no status function.
    conditions = [str(job.get("if", "")) for job in _jobs().values()]
    # Act
    replaced = any(function in condition for condition in conditions)
    # Assert
    assert not replaced


def test_a_failed_test_step_cannot_be_ignored():
    # Arrange
    suite = _suite()
    # Act
    ignoring = [
        part
        for part in [suite, *suite["steps"]]
        if "continue-on-error" in part or "if" in part
    ]
    # Assert
    assert ignoring == []


# --- 4. no build or publication from a cache -----------------------------------


@pytest.mark.parametrize("name", ["preflight", "publish", "release"])
def test_no_job_around_the_publication_restores_a_cache(name):
    # Arrange
    steps = _jobs()[name]["steps"]
    # Act
    cached = [
        step
        for step in steps
        if step.get("uses", "").startswith("actions/cache")
        or "cache" in step.get("with", {})
        or (
            step.get("uses", "").startswith("astral-sh/setup-uv")
            and step.get("with", {}).get("enable-cache") is not False
        )
    ]
    # Assert
    assert cached == []


def test_the_tests_write_no_cache():
    # Arrange
    (uv,) = [s for s in _suite()["steps"] if "setup-uv" in s.get("uses", "")]
    # Act
    enabled = uv["with"]["enable-cache"]
    # Assert
    assert enabled is False
