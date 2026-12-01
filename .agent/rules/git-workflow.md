# Git workflow

Keep `master` for stable releases and `develop` for reviewed integration. Branch `feature/*` from develop and open feature PRs against develop. Stabilize approved scope on `release/x.y.z` from develop, with a reviewed PR targeting master. Start urgent `hotfix/*` work from master and integrate reviewed changes back to develop. Use meaningful atomic Conventional Commits and preserve release merge provenance. Run tracked hooks. Preserve history and branches, avoid direct feature commits to integration branches, and leave approvals and merges to maintainers.
