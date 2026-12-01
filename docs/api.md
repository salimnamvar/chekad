# Public interface

The foundation exports the import namespace `chekad`. Importing it leaves tracing, standard streams and logging configuration under the host application's control.

Run `PYTHONPATH=src scripts/environment.sh python -m chekad --help` from the repository root. The module prints help and exits successfully. Unknown options use argparse's usage error behavior and exit code 2.

The foundation has no public profiling callables or record format. The authoritative version is in `pyproject.toml`. After publication, consumers can query installed metadata through `importlib.metadata.version("chekad")`.
