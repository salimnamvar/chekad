# Release and publication

## Owner setup

- Protect master and develop with pull requests, required approval and the **Quality and distributions** check. Require approval on the current PR head and preserve merge commits for release PRs. Protect tag creation and updates for `v*`, allowing authorized release maintainers to create tags.
- Arrange an independent human reviewer before opening a release PR. The owner may grant a trusted collaborator repository write access to review an owner-authored PR, or have the collaborator author the release PR so the owner can review it. The author cannot approve their own PR. Publication requires an eligible reviewer whose latest decisive GitHub review approves the exact release head. The gate checks effective repository write access or admin access through GitHub’s permissions API and excludes the PR author and bot accounts. If independent review is unavailable, hold the release. [GitHub collaborator permissions](https://docs.github.com/en/rest/collaborators/collaborators#get-repository-permissions-for-a-user)
- Create the GitHub Actions environment `pypi`. Restrict deployments to release tags and require a maintainer reviewer where available. Review release workflow changes with the same care as the release.
- Confirm ownership and redistribution rights for every included contribution and verify the PyPI name is available or held by the project owner. Register a pending Trusted Publisher for a new project, or a Trusted Publisher under the existing owned project. Use owner `salimnamvar`, repository `chekad`, workflow `publish.yml`, environment `pypi`. Pending registration leaves the name available until first publication. [PyPI setup](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

## Prepare and approve

1. Create `release/0.1.0` from approved develop. Verify version in pyproject.toml, finalize the changelog, review README, examples and the applicable system models, and run shared quality, integration, benchmark and distribution checks.
2. Open a PR to master. Require passing CI and explicit approval of the final release head. Use GitHub's merge-commit strategy. Retain the release branch through publication and provenance verification.
3. Verify the merge commit against master and the approved release head. With explicit release authorization, create an annotated `v0.1.0` tag on that merge commit and push the tag. Submit a reviewed reconciliation PR to develop.

The tag workflow checks exact semantic version, the annotated tag object, master first-parent history, merged PR and review provenance, and version availability. It reruns checks on the tag and builds the artifacts once. The protected publish job uploads via OIDC. A separate job compares both PyPI hashes with those artifacts before generating the GitHub Release and attaching its distributions.

## Verify and recover

After publication, verify resolution from outside the checkout. Use the Chekad Conda interpreter with `PYTHONPATH` unset. The dry run uses PyPI's official index and ignores any installed distribution. Inspect the report URL for the official `files.pythonhosted.org` host and compare its hash with the release.

```bash
env -u PYTHONPATH conda run -n chekad python -m pip --isolated install \
  --dry-run --ignore-installed --no-cache-dir --index-url https://pypi.org/simple \
  --report chekad-pypi.json chekad==0.1.0
```

If a gate or upload fails, preserve the Actions log and inspect PyPI first. With zero uploaded files, correct the owner-side configuration and retry the failed run on the same immutable release source. If artifacts were partially uploaded or source changes are needed after tagging, preserve the tag and version, and prepare a newly approved patch release. When both hashes match and only the GitHub Release job failed, rerun the failed job using the original workflow artifact. If the release was already created, compare its attachments to the validated archives before completing any missing attachments. Never overwrite or reuse published versions.
