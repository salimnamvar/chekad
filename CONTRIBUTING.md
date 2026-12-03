# Contributing

Use a named Conda environment from the repository root. For a new environment run `conda env create -f environment.yml`. For an existing environment first verify its interpreter with `conda run -n chekad python --version`, then use `conda env update -n chekad -f environment.yml` to synchronize it. Activate with `conda activate chekad` if desired. Run `scripts/bootstrap.sh` to install the third-party build and development dependencies declared in pyproject.toml. Build and tool versions are pinned. Pip uses the checked-in constraints reproduced from the Linux Python 3.13 environment. Conda resolves compatible platform builds.

Install tracked hooks in this clone with `git config --local core.hooksPath .githooks`. Pre-commit runs repository-wide lint, format and structural checks. Pre-push additionally runs strict typing and all tests. Both use the same Conda environment as CI.

The shared gate checks for installed Chekad metadata before setting the source import path. Full checks also validate GitHub workflows with the Conda-pinned actionlint.

```bash
scripts/environment.sh scripts/quality.sh full
PYTHONPATH=src scripts/environment.sh python -m pytest
PYTHONPATH=src scripts/environment.sh python -m chekad --help
scripts/environment.sh scripts/distributions.sh dist
```

Use a fresh output directory for each artifact validation run. The package runs from `src`, and distribution inspection reads archive members without installing the package. Start features from develop and submit reviewed PRs against develop. See [AGENTS.md](AGENTS.md) for engineering rules, the [branch workflow](.agent/rules/git-workflow.md), and the [release guide](.agent/workflows/release.md).

Render the system models locally with [PlantUML](https://plantuml.com/) and Graphviz. The C4 views use the [C4-PlantUML](https://github.com/plantuml-stdlib/C4-PlantUML) macros bundled in PlantUML's standard library. With a full PlantUML JAR available, run `java -DPLANTUML_SECURITY_PROFILE=SANDBOX -jar plantuml.jar -tsvg -o /tmp/chekad-diagrams 'docs/**/*.puml'`.
