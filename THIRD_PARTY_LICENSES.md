# Third-party dependencies

No mandatory direct runtime packages, external model weights or bundled third-party assets. Python standard library (PSF license and bundled SQLite under its own public-domain terms) is supplied by the operator.

Build-only setuptools 84.1.0: MIT according to installed distribution metadata inspected during development. Source: https://github.com/pypa/setuptools. Build dependency used for standard Python packaging, not runtime. Exact build artifact, build transitive dependency/license review and SBOM remain release gates. CI references official checkout v4 and setup-python v5 actions, not redistributed by DocRefactor; immutable action pinning and review remain CI hardening tasks.

Do not adopt additional dependencies without recording actual version, license, selected extras, transitive notices and tests. No third-party or private source copied into this increment.

## Optional server profile

Core CLI has no direct runtime packages. Server extra uses the following exact package versions (including transitive runtime closure). No third-party code or wheels are vendored. Normal package installs retain upstream notices. License files/metadata inspected for locally available transitive packages; FastAPI, Starlette, Uvicorn and OpenTelemetry API versioned upstream project metadata inspected; Colorama's release metadata checked. Exact selected wheel license/SBOM and vulnerability audit remain release gates. No OpenTelemetry SDK/exporter, FastAPI standard extras or external telemetry destination configured.

| Package | Version | License | Upstream |
|---|---|---|---|
| FastAPI | 0.165.1 | MIT | https://github.com/fastapi/fastapi |
| Starlette | 1.10.0 | BSD-3-Clause | https://github.com/Kludex/starlette |
| Uvicorn | 0.55.0 | BSD-3-Clause | https://github.com/Kludex/uvicorn |
| Pydantic / core | 2.13.5 / 2.46.5 | MIT | https://github.com/pydantic/pydantic |
| AnyIO | 4.14.2 | MIT | https://github.com/agronholm/anyio |
| typing-extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| typing-inspection | 0.4.4 | MIT | https://github.com/pydantic/typing-inspection |
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| annotated-doc | 0.0.4 | MIT | https://github.com/fastapi/annotated-doc |
| OpenTelemetry API | 1.45.2 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python |
| idna | 3.17 | BSD-3-Clause | https://github.com/kjd/idna |
| Click | 8.1.8 | BSD-3-Clause | https://github.com/pallets/click |
| h11 | 0.16.0 | MIT | https://github.com/python-hyper/h11 |
| Colorama (Windows) | 0.4.6 | BSD-3-Clause | https://pypi.org/project/colorama/0.4.6/ |

FastAPI/Pydantic provide typed API contracts, validation and ASGI routing; Uvicorn provides a maintained HTTP server. The remaining packages are pinned transitive dependencies. Earlier FastAPI/Starlette versions were not selected because the newer security fixes are relevant (see https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r and https://github.com/Kludex/starlette/security).

## Development-only browser test profile

Playwright 1.57.0 (Apache-2.0), pyee 13.0.1 (MIT), greenlet 3.5.1 (MIT AND PSF-2.0), typing-extensions as above: installed distribution metadata inspected. Playwright downloads Chromium only in the explicit browser CI job, not in application install or startup. Browser binaries and their third-party notices are not redistributed by DocRefactor; review separately before bundling. Used for real local browser authentication, navigation, XSS smoke and logout tests.

## Optional Linux PDF profile

pypdf 7.2.0, BSD-3-Clause, Python >=3.10; exact release metadata and upstream security documentation reviewed: https://pypi.org/project/pypdf/7.2.0/ and https://pypdf.readthedocs.io/en/stable/user/security.html. No extras (crypto/image/fonts/brotli) selected. Python >=3.11 needs no mandatory pypdf runtime dependency. The upstream wheel SHA-256 advertised by PyPI is 5edb9b033dd55cecead9303370e6854c1a3b979669bde1c46024cde0228405b1; normal pip installs are version-pinned, not hash-locked. No code vendored. Exact installed notices/SBOM, vulnerability and adversarial parser audit remain release gates. PDF runs only on Linux with worker resource limits; encrypted documents are rejected, not decrypted. OOXML adapters use the Python standard library (zipfile/Expat).

Linux CI at 3f746126a2bdf5759af39c17ee2f1dbd5ef8299e installed the pinned PDF profile and passed pip check and all 11 format tests after install (including encrypted and blank PDF cases). This verifies installation and behavior, not a complete license/security audit of the installed artifact.

## Installed dependency inventory gate

The dedicated Linux/Windows CI job creates a clean virtual environment, verifies the core and server profiles (plus PDF and browser-test profiles on Linux), runs pip check and compares all installed distributions with exact declared pins (excluding recorded pip/setuptools/wheel bootstrap tooling). It reports installed license expressions/classifiers, hashes of legacy License metadata, notice paths/hashes and RECORD text hashes, and checks notice SHA-256 where recorded. It refuses unexpected distributions, missing pins and missing license evidence. No package code is imported by the inventory script. This is not a wheel hash lock, whole-package RECORD integrity check, complete SPDX/CycloneDX SBOM, review of bundled native/browser assets, or CVE/security/license-compliance audit. Those remain release gates. Reports are JSON in CI logs, not application telemetry.

Verified at code SHA 800c86c16c0cd7cd0ea7a0db1ad71b039aaed695 in push 47527441110 and PR 47527445255. Both isolated dependency jobs passed in each run. Inspected push logs: core has only DocRefactor (plus pip bootstrap); server has 14 third-party distributions on Linux and 15 on Windows; combined Linux server/PDF/browser-test has 18 third-party distributions. All inspected notices have SHA-256 matching installed RECORD, including both greenlet notices. The legacy BSD classifiers of click/colorama and MIT classifiers of h11/pyee are accompanied by installed notices; the script does not infer a precise SPDX expression from a generic classifier. Full notice interpretation, wheel/build artifact provenance, OS/native assets and vulnerability review remain separate tasks.

## CI provenance and advisory gate

Official `actions/checkout` v4 and `actions/setup-python` v5 refs were resolved from their upstream repositories to `11d5960a326750d5838078e36cf38b85af677262` and `a26af69be951a213d495a4c3e4e4022e16d87065`. CI pins these exact commits and disables checkout credential persistence. This is not a full audit of their bundled JavaScript or runner image. A separate CI-only standard-library OSV querybatch check sends the union of public PyPI build/runtime/test dependency names and exact versions from pyproject.toml (including platform-specific pins), not DocRefactor state. A finding or incomplete response fails the job; no ignored advisory IDs or runtime telemetry. Source: https://google.github.io/osv.dev/post-v1-querybatch/ and https://docs.github.com/en/actions/reference/security/secure-use. Advisory coverage excludes Python/OS/native/browser binaries, CI action code, bootstrap tools and artifacts. No claim of absence of unknown vulnerabilities.

Initial OSV gate at 49ac4c3bbfa0e833a66465a1631b21315c6929fa reported nine advisory identifiers across three declared packages (some identifiers alias the same issue). AnyIO 4.13.0: GHSA-5p39-cfhj-2xmp, GHSA-82r6-8w77-94w6, PYSEC-2026-4024, PYSEC-2026-4025; OpenTelemetry API 1.44.0: GHSA-mf5v-w3w3-f6cg, GHSA-xcq7-p3pf-p88h; setuptools 82.0.1: GHSA-h35f-9h28-mq5c, GHSA-xmj3-9gf7-h52w, PYSEC-2026-3447. Both advisory jobs correctly failed. Updated exact pins to AnyIO 4.14.2 (MIT), OpenTelemetry API 1.45.2 (Apache-2.0), setuptools 84.1.0 (MIT), following affected/fixed ranges and release metadata at https://pypi.org/project/anyio/4.14.2/, https://pypi.org/project/opentelemetry-api/1.45.2/, https://pypi.org/project/setuptools/84.1.0/. Advisory records available at https://osv.dev/ using those IDs. New full CI and fresh OSV result required; no suppression. This does not establish application exploitability or absence of other issues.

Installed integrity gate now verifies each digest-bearing RECORD entry of the declared installed distributions (including generated launchers inside the venv), checking SHA-256/384/512 and declared size, bounded file count and byte total, and confinement to the isolated environment. It records unchecked entries separately; it does not pretend RECORD itself or generated bytecode is hash-verified. This comparison is against installed metadata, not trusted wheel hashes or a signature. Pip/bootstrap tools, unlisted files, native OS/Chromium components and build artifacts remain outside this check. No distribution code is imported to inspect it.

Final evidence at b81d7c49852bcf7f657bf0a9ec3305d70d0b653f: both ten-job workflows passed (47548871847, 47548876047). OSV returned complete no-known-findings results across all 20 declared package/version pairs after the three pin updates; no ignored IDs. Installed RECORD checks passed: Linux full profile 1,092 verified files (149,099,454 bytes), 559 unhashed entries; Windows server 527 verified files (11,541,624 bytes), 416 unhashed entries, from inspected push logs. The three updated versions are reflected in the current table; prior version statements refer to historical checks. This is a point-in-time assessment; OSV may change and does not cover OS/Chromium/actions/bootstrap/wheel authenticity. No runtime network access was introduced.
