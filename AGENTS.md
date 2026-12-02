# Chekad engineering guidance

Chekad measures and analyzes Python execution and memory while preserving host behavior. Keep the library typed, small, testable, dependency-light and free from import-time effects. Apply KISS, DRY, YAGNI and separation of concerns. Prefer composition and add abstractions when a demonstrated requirement warrants them.

Before implementing, reviewing or modifying code, inspect the branch, HEAD and worktree, then explicitly open the applicable rules below. Agents must load these files themselves. Apply the same standards to human and AI contributions.

- Python changes and reviews require [safe coding](.agent/rules/python-safe-coding.md), [code quality](.agent/rules/code-quality.md) and [testing](.agent/rules/testing.md).
- Architectural or dependency changes require [architecture rules](.agent/rules/architecture.md) and the [profiling components](docs/c4/03-1-profiling-execution-components.puml) and [analysis components](docs/c4/03-2-analysis-application-components.puml).
- Local execution requires [environment rules](.agent/rules/environment.md).
- Branches, commits and pull requests require [Git workflow](.agent/rules/git-workflow.md).
- Follow the relevant workflow for [feature development](.agent/workflows/feature-development.md), [code review](.agent/workflows/code-review.md) or [release](.agent/workflows/release.md).
- For GitHub-assigned work and review iterations, follow [autonomous development](.agent/workflows/autonomous-development.md).

Done means the scoped change follows these rules, tests and applicable quality gates pass, documentation matches behavior, only redistributable content is present, branch state is understood, and remaining limitations are recorded. Preserve unrelated changes. Keep private data, credentials, local installations of Chekad, and lint suppressions out of the workflow.
