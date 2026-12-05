# Third-party dependencies

No direct runtime packages, external model weights or bundled third-party assets. Python standard library (PSF license and bundled SQLite under its own public-domain terms) is supplied by the operator.

Build-only setuptools 82.0.1: MIT according to installed distribution metadata inspected during development. Source: https://github.com/pypa/setuptools. Build dependency used for standard Python packaging, not runtime. Exact build artifact, build transitive dependency/license review and SBOM remain release gates. CI references official checkout v4 and setup-python v5 actions, not redistributed by DocRefactor; immutable action pinning and review remain CI hardening tasks.

Do not adopt additional dependencies without recording actual version, license, selected extras, transitive notices and tests. No third-party or private source copied into this increment.
