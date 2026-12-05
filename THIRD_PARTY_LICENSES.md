# Third-party dependencies

No direct runtime packages, external model weights or bundled third-party assets. Python standard library (PSF license and bundled SQLite under its own public-domain terms) is supplied by the operator.

Build-only setuptools 82.0.1: MIT according to installed distribution metadata inspected during development. Source: https://github.com/pypa/setuptools. Build dependency used for standard Python packaging, not runtime. Exact build artifact, build transitive dependency/license review and SBOM remain release gates. CI references official checkout v4 and setup-python v5 actions, not redistributed by DocRefactor; immutable action pinning and review remain CI hardening tasks.

Do not adopt additional dependencies without recording actual version, license, selected extras, transitive notices and tests. No third-party or private source copied into this increment.

## Optional server profile

Core CLI has no direct runtime packages. Server extra uses the following exact package versions (including transitive runtime closure). No third-party code or wheels are vendored. Normal package installs retain upstream notices. License files/metadata inspected for locally available transitive packages; FastAPI, Starlette, Uvicorn and OpenTelemetry API versioned upstream project metadata inspected; Colorama's release metadata checked. Exact selected wheel license/SBOM and vulnerability audit remain release gates. No OpenTelemetry SDK/exporter, FastAPI standard extras or external telemetry destination configured.

| Package | Version | License | Upstream |
|---|---|---|---|
| FastAPI | 0.165.1 | MIT | https://github.com/fastapi/fastapi |
| Starlette | 1.10.0 | BSD-3-Clause | https://github.com/Kludex/starlette |
| Uvicorn | 0.55.0 | BSD-3-Clause | https://github.com/Kludex/uvicorn |
| Pydantic / core | 2.13.5 / 2.46.5 | MIT | https://github.com/pydantic/pydantic |
| AnyIO | 4.13.0 | MIT | https://github.com/agronholm/anyio |
| typing-extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| typing-inspection | 0.4.4 | MIT | https://github.com/pydantic/typing-inspection |
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| annotated-doc | 0.0.4 | MIT | https://github.com/fastapi/annotated-doc |
| OpenTelemetry API | 1.44.0 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python |
| idna | 3.17 | BSD-3-Clause | https://github.com/kjd/idna |
| Click | 8.1.8 | BSD-3-Clause | https://github.com/pallets/click |
| h11 | 0.16.0 | MIT | https://github.com/python-hyper/h11 |
| Colorama (Windows) | 0.4.6 | BSD-3-Clause | https://pypi.org/project/colorama/0.4.6/ |

FastAPI/Pydantic provide typed API contracts, validation and ASGI routing; Uvicorn provides a maintained HTTP server. The remaining packages are pinned transitive dependencies. Earlier FastAPI/Starlette versions were not selected because the newer security fixes are relevant (see https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r and https://github.com/Kludex/starlette/security).

## Development-only browser test profile

Playwright 1.57.0 (Apache-2.0), pyee 13.0.1 (MIT), greenlet 3.5.1 (MIT AND PSF-2.0), typing-extensions as above: installed distribution metadata inspected. Playwright downloads Chromium only in the explicit browser CI job, not in application install or startup. Browser binaries and their third-party notices are not redistributed by DocRefactor; review separately before bundling. Used for real local browser authentication, navigation, XSS smoke and logout tests.
