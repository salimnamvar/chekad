# chekad
Performance profiling and analytics toolkit for Python applications.

Chekad takes its name from the Achomi word **چِکَد**, associated with quantification: how much or how many. The project aims to make Python performance measurements reproducible and usable in automated analysis, with minimal impact on the measured application.

## Function timing

Time synchronous functions, bound methods and coroutines in integer nanoseconds. Function timings use an inclusive monotonic clock and coroutine timings include suspension. The sink receives one sample on exit, including on exceptions or cancellation.

```bash
conda env create -f environment.yml
scripts/bootstrap.sh
PYTHONPATH=src conda run --no-capture-output -n chekad python examples/function_timing.py
```

Once version 0.1.0 is published, install it from the official index with `python -m pip install --index-url https://pypi.org/simple chekad==0.1.0`.

See the [examples](examples/) for line timing, call statistics, memory and DuckDB recording, [contributing](CONTRIBUTING.md) for development, and the [system models](docs/) for measurement and recording contracts. [Issue #4](https://github.com/salimnamvar/chekad/issues/4) tracks implementation order. Chekad is licensed under the [Apache License 2.0](LICENSE).
