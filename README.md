# chekad
Performance profiling and analytics toolkit for Python applications.

Chekad takes its name from the Achomi word **چِکَد**, associated with quantification: how much or how many. The project aims to make Python performance measurements reproducible and usable in automated analysis, with minimal impact on the measured application.

## Foundation preview

The Python package can be imported and its command-line entry point displays help. Timing, memory measurements, recording, analytics and reporting are planned in the [roadmap](docs/roadmap.md). The [architecture](docs/architecture.md) describes the proposed measurement semantics and limitations.

```bash
conda env create -f environment.yml
scripts/bootstrap.sh
PYTHONPATH=src conda run --no-capture-output -n chekad python -m chekad --help
```

Once version 0.1.0 is published, install it from the official index with `python -m pip install --index-url https://pypi.org/simple chekad==0.1.0`.

See [contributing](CONTRIBUTING.md) for development and [the API guide](docs/api.md) for current behavior. Chekad is licensed under the [Apache License 2.0](LICENSE).
