#!/usr/bin/env bash
set -euo pipefail
fail() { echo "$*" >&2; exit 1; }
version=$(python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
tag=${GITHUB_REF_NAME:?}
[[ "${GITHUB_REF_TYPE:?}" == tag && "$tag" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || fail "Expected a stable semantic-version tag"
[[ "$tag" == "v$version" && "$(git cat-file -t "refs/tags/$tag")" == tag ]] || fail "Tag must be annotated and match pyproject.toml"
commit=$(git rev-parse "refs/tags/$tag^{commit}")
[[ "$commit" == "$(git rev-parse HEAD)" ]] || fail "Checkout does not match tag commit"
git rev-list --first-parent origin/master | awk -v commit="$commit" '$0 == commit {found=1} END {exit !found}' || fail "Tag is outside master first-parent history"
read -r first second extra <<< "$(git show -s --format=%P "$commit")"
[[ -n "$first" && -n "$second" && -z "$extra" ]] || fail "Release commit must have exactly two parents"
repository=${GITHUB_REPOSITORY:?}
pull=$(gh api --paginate "repos/$repository/commits/$commit/pulls?per_page=100" | jq -ers \
    --arg repo "$repository" --arg branch "release/$version" --arg commit "$commit" --arg head "$second" '
    [ .[][] | select(.merged_at != null and .merge_commit_sha == $commit and .base.ref == "master"
         and .base.repo.full_name == $repo and .head.repo.full_name == $repo
         and .head.ref == $branch and .head.sha == $head) ]
    | if length == 1 then .[0].number else error("No matching merged release PR") end')
gh api --paginate "repos/$repository/pulls/$pull/reviews?per_page=100" | jq -es --arg head "$second" '
    [ .[][] | select(.state != "COMMENTED" and .state != "PENDING") ]
    | group_by(.user.id)
    | any(.[] | last; .state == "APPROVED" and .commit_id == $head
         and (.author_association == "OWNER" or .author_association == "MEMBER" or .author_association == "COLLABORATOR"))' \
    >/dev/null
printf 'Verified %s from approved pull request #%s\n' "$tag" "$pull"
status=$(curl --silent --show-error --retry 3 --output /dev/null --write-out '%{http_code}' \
    "https://pypi.org/pypi/chekad/$version/json")
if [[ "$status" != 404 ]]; then
    echo "Expected an unpublished version from PyPI, got HTTP $status" >&2
    exit 1
fi
