"""Exercise release decision logic with deterministic Git and API responses."""

import json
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
    local endpoint=$2
    if [[ "$endpoint" == --paginate ]]; then endpoint=$3; fi
    case "$endpoint" in
        */commits/*/pulls*) jq -n --arg branch "$TEST_PR_BRANCH" '
            [{number:42,user:{id:42},merged_at:"date",merge_commit_sha:"tag-commit",
              base:{ref:"master",repo:{full_name:"example/chekad"}},
              head:{ref:$branch,sha:"release-head",repo:{full_name:"example/chekad"}}}]' ;;
        */pulls/42/reviews*) printf "%s\n" "$TEST_REVIEWS" ;;
        */collaborators/*/permission)
            reviewer=${endpoint%/permission}
            reviewer=${reviewer##*/}
            jq -nr --arg reviewer "$reviewer" --argjson permissions "$TEST_PERMISSIONS" '
                $permissions[$reviewer] // "none"'
            ;;
        *) exit 2 ;;
    esac
}
curl() { echo "$TEST_HTTP"; }
export -f git gh curl
scripts/release-gate.sh
"""


def _review(
    *, a_user_id: int = 1, a_state: str = "APPROVED", a_head: str = "release-head", a_type: str = "User"
) -> dict[str, object]:
    return {
        "user": {"id": a_user_id, "login": f"reviewer-{a_user_id}", "type": a_type},
        "commit_id": a_head,
        "author_association": "OWNER",
        "state": a_state,
    }


@pytest.mark.parametrize(
    ("a_override", "a_approved"),
    [
        ({}, True),
        ({"TEST_TAG_TYPE": "commit"}, False),
        ({"TEST_MASTER_HISTORY": "other-commit"}, False),
        ({"TEST_PR_BRANCH": "develop"}, False),
        ({"TEST_REVIEWS": json.dumps([_review(a_head="old-head")])}, False),
        ({"TEST_REVIEWS": json.dumps([_review(), _review(a_state="CHANGES_REQUESTED")])}, False),
        ({"TEST_REVIEWS": json.dumps([_review(), _review(a_state="DISMISSED")])}, False),
        ({"TEST_REVIEWS": json.dumps([_review(), _review(a_state="COMMENTED")])}, True),
        ({"TEST_REVIEWS": json.dumps([_review(a_user_id=2), _review()])}, True),
        ({"TEST_PERMISSIONS": json.dumps({"reviewer-1": "read"})}, False),
        ({"TEST_REVIEWS": json.dumps([_review(a_user_id=42)]), "TEST_PERMISSIONS": '{"reviewer-42":"admin"}'}, False),
        ({"TEST_REVIEWS": json.dumps([_review(a_type="Bot")])}, False),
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
        "TEST_REVIEWS": json.dumps([_review()]),
        "TEST_PERMISSIONS": json.dumps({"reviewer-1": "write"}),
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
