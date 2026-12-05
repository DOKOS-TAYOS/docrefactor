# DocRefactor

Local-first, human-supervised document inventory and refactoring for existing enterprise file stores.

**Development preview (0.1.0a1).** The current increment is a model-free CLI for metadata-only auditing of explicitly selected, trusted, read-only copies. No content parsing, cloud requests, source writes, deletion, or AI is implemented. Do not run against production stores. See [development status](docs/DEVELOPMENT_STATUS.md) and [security](SECURITY.md).

## Quick start

Python 3.11 or 3.12 on Windows or Linux (CI targets; see status for actual evidence). From a checkout:

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
python -m pip install .
docrefactor demo ./synthetic-demo
docrefactor check ./synthetic-demo/docrefactor.toml
docrefactor scan ./synthetic-demo/docrefactor.toml
docrefactor report ./synthetic-demo/docrefactor.toml
```

The demo creates a new directory only, with fictional files and a ground-truth manifest. For an explicitly prepared copy, create a new workspace with `docrefactor init ./audit-workspace`, edit its TOML roots, and run check, scan and report. The state directory must be on trusted local storage outside every source root. Do not share workspace files or commit them.

Exit codes: 0 success, 1 operational/configuration failure, 2 command usage error (argparse), 3 partial scan. Output is JSON; errors contain category codes, not source paths. Repeated scans preserve prior observations in SQLite. Path-based identity does not establish rename continuity. No model or external service is needed.

## Development

```sh
python -m pip install .
python -m unittest discover -s tests -v
```

Architecture and constraints: [ADR](docs/ARCHITECTURE.md). Licensed under MIT.
