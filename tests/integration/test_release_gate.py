"""Exercise release decision logic with deterministic Git and API responses."""

import os
import subprocess
import tomllib
from pathlib import Path

import pytest

MOCK_RELEASE = """\
git() {
    case "$1" in
        cat-file) echo "$TEST_TAG_TYPE" ;;
        rev-parse) echo tag-commit ;;
        rev-list) echo "$TEST_MASTER_HISTORY" ;;
        show) echo 'master-parent release-head' ;;
        *) exit 2 ;;
    esac
}
gh() {
    case "$3" in
        */commits/*/pulls*) jq -n --arg branch "$TEST_PR_BRANCH" '
            [{number:42,merged_at:"date",merge_commit_sha:"tag-commit",
              base:{ref:"master",repo:{full_name:"example/chekad"}},
              head:{ref:$branch,sha:"release-head",repo:{full_name:"example/chekad"}}}]' ;;
        */pulls/42/reviews*) jq -n --arg state "$TEST_REVIEW_STATE" '
            [{user:{id:1},commit_id:"release-head",author_association:"OWNER",state:$state}]' ;;
        *) exit 2 ;;
    esac
}
curl() { echo "$TEST_HTTP"; }
export -f git gh curl
scripts/release-gate.sh
"""


@pytest.mark.parametrize(
    ("a_override", "a_approved"),
    [
        ({}, True),
        ({"TEST_TAG_TYPE": "commit"}, False),
        ({"TEST_MASTER_HISTORY": "other-commit"}, False),
        ({"TEST_PR_BRANCH": "develop"}, False),
        ({"TEST_REVIEW_STATE": "CHANGES_REQUESTED"}, False),
        ({"TEST_HTTP": "200"}, False),
        ({"GITHUB_REF_TYPE": "branch"}, False),
    ],
)
def test_release_gate(a_override: dict[str, str], a_approved: bool) -> None:
    """Only annotated tags on an approved release merge with an unused version pass."""
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    env = os.environ | {
        "GITHUB_REF_TYPE": "tag",
        "GITHUB_REF_NAME": f"v{version}",
        "GITHUB_REPOSITORY": "example/chekad",
        "TEST_TAG_TYPE": "tag",
        "TEST_MASTER_HISTORY": "tag-commit",
        "TEST_PR_BRANCH": f"release/{version}",
        "TEST_REVIEW_STATE": "APPROVED",
        "TEST_HTTP": "404",
    }
    result = subprocess.run(
        ["bash", "-c", MOCK_RELEASE],
        env=env | a_override,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) == a_approved, result.stdout + result.stderr
