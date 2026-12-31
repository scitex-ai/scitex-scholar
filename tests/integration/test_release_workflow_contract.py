"""Check that PyPI receives the inspected artifacts of a tested main commit."""

import ast
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"
RELEASE = WORKFLOWS / "pypi-publish-and-github-release-on-tag.yml"
JOBS = ("prove", "build", "inspect", "install", "publish", "github-release")


def _workflow():
    return yaml.safe_load(RELEASE.read_text())


def _job(name):
    return _workflow()["jobs"][name]


def _action(step):
    return step.get("uses", "").split("@", 1)[0]


def _checkout(name):
    (checkout,) = [
        step for step in _job(name)["steps"] if _action(step) == "actions/checkout"
    ]
    return checkout["with"]


def _proof_script():
    (step,) = [
        step for step in _job("prove")["steps"] if "COMMIT" in step.get("env", {})
    ]
    return step["run"].split("\n", 1)[1].rsplit("\nP", 1)[0]


def test_release_requires_success_in_every_preceding_stage():
    # Arrange
    jobs = _workflow()["jobs"]

    # Act
    dependencies = {name: job.get("needs") for name, job in jobs.items()}

    # Assert
    assert dependencies == {
        "prove": None,
        "build": "prove",
        "inspect": "build",
        "install": ["build", "inspect"],
        "publish": ["prove", "build", "inspect", "install"],
        "github-release": ["prove", "build", "inspect", "publish"],
    }


@pytest.mark.parametrize("name", JOBS)
def test_job_does_not_bypass_a_failed_or_skipped_predecessor(name):
    # Arrange
    job = _job(name)

    # Act
    condition = job.get("if")

    # Assert
    assert (condition, job.get("continue-on-error", False)) == (
        {"prove": "github.event_name == 'push' || github.ref == 'refs/heads/main'"}.get(
            name
        ),
        False,
    )


@pytest.mark.parametrize("name", JOBS)
def test_steps_do_not_ignore_failure_or_skip_a_check(name):
    # Arrange
    steps = _job(name)["steps"]

    # Act
    unchecked = [step for step in steps if "continue-on-error" in step or "if" in step]

    # Assert
    assert unchecked == []


def test_proof_requires_all_python_tests_and_other_release_checks():
    # Arrange
    module = ast.parse(_proof_script())

    # Act
    (needed,) = [
        ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "NEEDED"
            for target in node.targets
        )
    ]

    # Assert
    assert set(needed) >= {
        "pytest-matrix / pytest-matrix-on-ubuntu-py3.11",
        "pytest-matrix / pytest-matrix-on-ubuntu-py3.12",
        "pytest-matrix / pytest-matrix-on-ubuntu-py3.13",
        "import-smoke / import-smoke-on-ubuntu-py3-12",
        "quality-audit / audit",
        "sphinx-via-org-reusable / docs-sphinx",
    }


def test_proof_counts_only_successful_checks_on_the_tagged_pull_request_tree():
    # Arrange
    script = _proof_script()

    # Act
    required = (
        'p["merge_commit_sha"] == commit',
        'p["base"]["ref"] == "main"',
        'git("merge-tree", "--write-tree", base, head) != files',
        "actions/runs?head_sha={head}",
        'item["event"] != ("pull_request_target" if path == CLA else "pull_request")',
        'item["conclusion"] != "success"',
        'if j["conclusion"] == "success"',
        '([] if cla else ["CLA"])',
        "if bad or missing:\n    sys.exit",
    )

    # Assert
    assert [fragment for fragment in required if fragment not in script] == []


def test_build_checks_out_the_proven_tag_commit():
    # Arrange
    prove = _job("prove")
    (resolve,) = [step["run"] for step in prove["steps"] if step.get("id") == "commit"]

    # Act
    checkout_chain = (
        _checkout("prove")["ref"],
        "commit=$(git rev-parse HEAD)" in resolve,
        "git rev-list --first-parent origin/main" in resolve,
        'grep -qx "$commit"' in resolve,
        'echo "commit=$commit" >> "$GITHUB_OUTPUT"' in resolve,
        prove["outputs"]["commit"],
        _checkout("build")["ref"],
    )

    # Assert
    assert checkout_chain == (
        "refs/tags/${{ inputs.tag || github.ref_name }}",
        True,
        True,
        True,
        True,
        "${{ steps.commit.outputs.commit }}",
        "${{ needs.prove.outputs.commit }}",
    )


def test_proof_and_build_have_only_the_required_read_permissions():
    # Arrange
    workflow = _workflow()

    # Act
    granted = {
        name: job.get("permissions", workflow["permissions"])
        for name, job in workflow["jobs"].items()
    }

    # Assert
    assert (workflow["permissions"], granted) == (
        {},
        {
            "prove": {"contents": "read", "actions": "read", "pull-requests": "read"},
            "build": {"contents": "read"},
            "inspect": {},
            "install": {},
            "publish": {"contents": "read", "id-token": "write"},
            "github-release": {"contents": "write"},
        },
    )


@pytest.mark.parametrize("name", ["prove", "build"])
def test_checkout_does_not_persist_the_read_token(name):
    # Arrange
    checkout = _checkout(name)

    # Act
    persisted = checkout["persist-credentials"]

    # Assert
    assert persisted is False


def test_release_does_not_receive_repository_secrets():
    # Arrange
    config = _workflow()

    # Act
    serialized = yaml.safe_dump(config, width=10_000)

    # Assert
    assert ("secrets." in serialized, "\n    secrets:" in serialized) == (False, False)


def test_only_the_proof_and_publication_api_steps_get_a_github_token():
    # Arrange
    jobs = _workflow()["jobs"]
    token = "github.token"

    # Act
    uses = {
        name: [
            step.get("env", {}).get("GH_TOKEN")
            for step in job["steps"]
            if token in yaml.safe_dump(step)
        ]
        for name, job in jobs.items()
    }

    # Assert
    assert {name: env for name, env in uses.items() if env} == {
        name: ["${{ github.token }}"] for name in ("prove", "publish", "github-release")
    }


def test_proof_passes_only_the_commit_and_release_notes_to_later_jobs():
    # Arrange
    job = _job("prove")

    # Act
    uploads = [
        step["with"]
        for step in job["steps"]
        if _action(step) == "actions/upload-artifact"
    ]

    # Assert
    assert (job["outputs"], uploads) == (
        {"commit": "${{ steps.commit.outputs.commit }}"},
        [
            {
                "name": "notes",
                "path": "${{ runner.temp }}/notes/",
                "if-no-files-found": "error",
            }
        ],
    )


@pytest.mark.parametrize("name", ["inspect", "install", "publish", "github-release"])
def test_release_uses_the_artifact_by_build_output_id(name):
    # Arrange
    steps = _job(name)["steps"]

    # Act
    downloads = [
        step["with"]
        for step in steps
        if _action(step) == "actions/download-artifact"
        and step["with"]["path"] == "dist"
    ]

    # Assert
    assert downloads == [
        {"artifact-ids": "${{ needs.build.outputs.artifact }}", "path": "dist"}
    ]


@pytest.mark.parametrize("name", ["publish", "github-release"])
def test_publication_rechecks_the_inspected_sums_and_the_live_tag(name):
    # Arrange
    steps = _job(name)["steps"]
    (guard,) = [step for step in steps if "COMMIT" in step.get("env", {})]

    # Act
    run = guard["run"]
    upload_follows_guard = (
        name == "publish"
        and steps.index(guard)
        < next(
            i
            for i, step in enumerate(steps)
            if _action(step) == "pypa/gh-action-pypi-publish"
        )
    ) or (
        name == "github-release"
        and run.index("gh release create") > run.index("--jq .sha")
    )
    tag_check = 'test "$(gh api "repos/$GITHUB_REPOSITORY/commits/refs/tags/$TAG" --jq .sha)" = "$COMMIT"'

    # Assert
    assert (
        guard["env"]["COMMIT"],
        guard["env"]["SUMS"],
        'test "$(cd dist && sha256sum -- *)" = "$SUMS"' in run,
        tag_check in run,
        upload_follows_guard,
    ) == (
        "${{ needs.prove.outputs.commit }}",
        "${{ needs.inspect.outputs.sums }}",
        True,
        True,
        True,
    )


@pytest.mark.parametrize("name", JOBS)
def test_release_jobs_do_not_restore_or_write_workflow_caches(name):
    # Arrange
    steps = _job(name)["steps"]

    # Act
    caches = [
        step
        for step in steps
        if _action(step).startswith("actions/cache")
        or "cache" in step.get("with", {})
        or (
            _action(step) == "astral-sh/setup-uv"
            and step.get("with", {}).get("enable-cache") is not False
        )
    ]

    # Assert
    assert caches == []
