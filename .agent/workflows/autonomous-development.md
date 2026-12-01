# Autonomous development

Use GitHub issues and pull request reviews as the source for assignments and acceptance criteria. Read the assigned issue, PR discussion, formal reviews and inline findings. Record the reviewed commit and distinguish maintainer decisions from advisory review.

1. Verify the authorized feature branch and load the applicable rules from AGENTS.md. Define a concise plan and trace each actionable finding to a change, test or verified existing correction.
2. Implement in scope using the [feature workflow](feature-development.md). Run the complete shared verification and package checks as applicable, correct failures, then commit, push and open or update the PR.
3. Record the reviewed SHA, implementation SHA, findings addressed, changes, actual verification, CI URL, blockers and current state in the PR. Keep sensitive provenance findings in private owner communication.
4. Retrieve new feedback and repeat while actionable work remains. Continue independent authorized work while review is pending. If review is the remaining dependency, report that state. AI review and an absence of findings do not establish maintainer acceptance.

Escalate ownership uncertainty, conflicting requirements, significant architecture changes, missing permissions, destructive operations, unmet approved requirements, and owner-controlled release actions. Follow the [Git rules](../rules/git-workflow.md) and [release workflow](release.md) for integration and publication authority.

The owner grants standing authorization for ordinary feature development and integration under the [Git rules](../rules/git-workflow.md). Distinguish blocking findings from improvements that can be tracked for later. Continue independent work when component reuse rights or another dependency remain unresolved.
