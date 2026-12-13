# Distribution and acceptance (Package 6)

Status: restricted installed-wheel and 100k synthetic scale checkpoint accepted; not release authorization.

PR #14 accepted at 8b78e875ad42ab623d5a1546f9f83dd35e87b7cd (push 47669309134, PR 47669331531; 36/36 jobs). All four push matrix logs 146144466333, 146144466413, 146144466465 and 146144466480 report 396 discovered tests and all five collection regressions passing. PR #14 merged at 86213bfc03ab6fac74fe4dda0e396f270da21a4b. Restricted historical collection checkpoint accepted; live rights, purpose grants, complete evidence, revocation anchor, retrieval and separately approved export remain gated.

Package 6 begins with clean installed-wheel and measured scale acceptance on Windows and Linux Python 3.12. A focused Distribution and scale workflow builds the local wheel using the existing pinned build backend and acquires the exact server dependency wheel closure, records the preview wheel SHA-256, installs the wheel in a fresh virtual environment without package-index access or runtime dependencies, runs installed CLI demo/check/scan/report, installs the server extra from the local wheelhouse without index access, verifies dependency consistency and all packaged web assets, then runs the existing 100k-file scale harness in a generated workspace. Manifest/bytes/delta counts and memory/process I/O observations must pass. Separate path-filtered/manual workflow avoids repeating 100k for unrelated commits; ordinary exact-head CI remains mandatory. No runtime change, dependency, schema, published wheel, release or source operation. Actual measurements pending; 1M scale, wheel provenance and full release gates remain open.

## Evidence and boundaries

The new workflow uses the existing pinned checkout/setup-python actions, read-only repository permissions and ephemeral runners. It builds a wheel from the checked-out revision and uses the existing pyproject dependency pins. Build/acquisition may contact public package sources; install steps use no-index and a local wheelhouse. No source or company data, paid service, credentials, artifact upload, signing or publishing is part of the workflow. Wheel SHA-256 is integrity evidence, not authenticity. The optional server import and nonempty packaged asset checks complement, not replace, ordinary API and browser tests.

The installed wheel runs the unchanged scale benchmark in a fresh generated workspace. Two complete scans, exact synthetic path/metadata/bytes/manifest verification, 1,000 controlled modifications and exact aggregate delta counts are mandatory. Require positive peak RSS/working set and available process I/O counters. Results are one sample per runner, process-wide counters, uncontrolled cache and local ephemeral storage; no physical I/O, native journal, SMB, real document workload, throughput SLA or 1M acceptance claim. See SCALE_BENCHMARK.md. Record exact head, workflow/job IDs, OS, Python/SQLite, phase times, memory, I/O and disk evidence when actually observed.

Before release: exact artifact provenance/authenticity and full SBOM, security/license review, supported native and optional deployment profiles, broader corpus/privacy/model/rights and live provider acceptance, 1M scale on suitable infrastructure, independent operator acceptance and accessibility/localization. Preserve every FR-01–22 and safety gate. No production deployment, active restore, retention deletion, source write, inference or export authorization.

### Partial distribution evidence at 5c1b4b8 (2026-12-06)

Ordinary CI push 47670125269 and PR 47670130019 passed. Distribution push 47670125303 and PR 47670130111: both Linux jobs passed; both Windows jobs failed installing the server extra, after successfully building/installing the base wheel and passing installed CLI smoke. Logs 146147063511 and 146147079554 show Git Bash left the absolute POSIX-style wheel path with [server] unconverted and pip resolved a nonexistent D:\\d\\a path. No Windows scale result at this head. Fix server extra installation by exact installed version and relative local wheelhouse, retaining no-index and wheel-only resolution.

Linux jobs 146147063984 and 146147079266 verified the installed wheel and all 13 web assets. Both completed the 100,000-file/401-directory fixture, two scans, 1,000 controlled modifications, 136,026,000 final logical bytes, matching manifests and exact aggregate delta (0 added, 0 missing, 1,000 metadata changed). Python 3.12.16, SQLite 3.45.1, x86-64, 4 logical CPUs. Initial scans 16.851496 and 15.536707 s; final scans 17.158369 and 15.922458 s; peak process resident memory 27,435,008 and 27,467,776 bytes; DB 109,936,640 and 109,883,392 bytes. Initial scan process write counters (wchar) 1,492,808,598 and 1,494,526,206 bytes; final scan 1,661,981,482 and 1,656,106,562 bytes. Counters are process-wide, not physical storage throughput. No cache control, only two Linux observations, no production or million-file claim. Wheel SHA-256 values 342f5112b5cb0085562adfcaaaeb34b0f5ca654179c99a2fba6d7eca81d9ab9f and 642bfac45da5f5a555fd515b1452b9a09d0cefdc6657cfc87bfa53c32311d04d are observed build fingerprints, not authenticated or reproducible-build evidence. Corrected exact-head CI pending.

## Accepted exact-head distribution evidence (2026-12-06)

PR #15 accepted at c519d34e612fcae929f341ec71951f637832ec58 (ordinary push 47671185739, PR 47671191110; distribution push 47671185725, PR 47671191123; 40/40 jobs). Merged at 7fc58d4da50912db1f8a62cced6a4663f303fc4f. All four distribution jobs installed the base and optional server wheels offline, checked 13 packaged web assets and completed the 100k-file benchmark. See DISTRIBUTION_ACCEPTANCE.md for measured evidence. This accepts the restricted installed-wheel and 100k synthetic checkpoint, not a release.

All four measurements: 100,000 files, 401 directories, 1,000 controlled modifications, 136,026,000 final logical bytes, exact manifest/source bytes and delta counts (0 added, 0 missing, 1,000 changed). Four logical CPUs per runner. Linux Python 3.12.16/SQLite 3.45.1, Windows Server 2025 Python 3.12.10/SQLite 3.49.1. Timings are seconds; memory and DB are bytes.

| Job | OS | Fixture | Initial scan | Initial validation | Final scan | Final validation | Delta | Peak RSS/working set | DB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 146150437782 | Linux | 3.211373 | 9.512889 | 13.399471 | 11.775467 | 13.289441 | 0.385559 | 27164672 | 109936640 |
| 146150454577 | Linux | 3.766876 | 11.095707 | 19.533409 | 11.571008 | 19.372517 | 0.569481 | 27557888 | 109883392 |
| 146150437538 | Windows | 26.116246 | 37.353582 | 29.210563 | 40.904788 | 29.413465 | 0.877328 | 29143040 | 112185344 |
| 146150454938 | Windows | 20.520418 | 18.410153 | 21.279590 | 20.051410 | 21.534506 | 0.661165 | 29536256 | 112242688 |

Initial scan process write-transfer counters (Linux wchar / Windows write_transfer_bytes), in table order: 1492808598, 1494526206, 1418910310, 1418836518. Final scan: 1661981482, 1656106562, 1592889050, 1576566866. Full phase counters in the exact job logs; these are not physical disk I/O. Pre-run free bytes: 90957840384, 90957791232, 157812195328, 236044316672. Each fresh runner has uncontrolled OS cache; no SLA or production storage claim. Observed wheel SHA-256 in table order:

- 900b30e3ee8f61cf6dbe703ba3e05dbaa6c10adcce10b02fa9be808425a5f2a4
- e606474ae3ff08c8c064d8580b25df02415a08cef6ff65db1934885d91227ecd
- fdf07054303933cfead962590e6086b0861e43f3d4e232f76519d3d2be467196
- 248b4fdf5a5418ee2395f639dcd4c14c7aa48b60b6fbdd202149ae17b6369c74

No artifact release, provenance/reproducibility proof or million-file execution. Product and release gates remain open.

PR #48 accepted at 50b920161948be7aee35f327589746bb6309cbbc (CI 47848408243, 12/12; synthetic research 47848408269, 6/6), merged at 968cda25665a2bec717144523c42676bbb1d3d0c. Linux 146730310572 and Windows 146730310865 discovered 441 tests and passed the two benchmark regressions; browser 146730311529 passed 21 tests. On nine author-labeled known cases, the verified assertions imply folder 4 correct / 1 wrong / 4 abstained (precision 80%, coverage 55.6%); reference 2 correct / 1 wrong / 6 abstained (precision 66.7%, coverage 33.3%). One unknown truth excluded. This is development evidence, not independent holdout quality. Do not tune against these cases.

## Local startup ergonomics

G startup ergonomics: opt-in --generate-token on serve and serve-setup creates a fresh 256-bit random hexadecimal credential only when stdin and stderr are terminals and the corresponding environment variable is absent (including empty values). Display credential once on terminal stderr after app construction succeeds; no file, environment, URL, stdout or browser launch. Terminal recording/scrollback remains a disclosure risk; use a private unrecorded terminal, do not share or reuse the token. Preserve existing hidden prompt and environment behavior by default, distinct setup/audit credential roles, existing validation, localhost, session/CSRF/guards. No model, source operation, dependency or workflow. Six focused regression methods, exact-head CI pending. Distribution-scale evidence is unchanged; no release or independent L1 acceptance.

PR #49 accepted at 9a1397fe29cf7e0cb64314b0d01e5bb35e3957ef (CI 47851123734, 12/12; synthetic research 47851123599, 6/6), merged at 41b44bf941e2aaed0ae940f43070f2a76a5bf92c. Linux 146739779666 and Windows 146739780400 discovered 447 core tests; four dependency-free startup tests passed, two optional startup tests were skipped before server installation and were not selected in the subsequent optional suite. Browser 146739779483 passed 21 tests. Add the existing startup suite to the server-extra step to close this specific coverage gap; no new workflow or job.

## Semantic classification evaluation preparation

L4 semantic evaluation preparation: fixed sixteen-case bilingual fictional annotation packet without labels, frozen manifest hash, exact label/result coverage and candidate-status validation, reject simulated restricted dispatch, actual folder/reference product baseline comparison, paired gains/losses and aggregate/eligible/language metrics. No actual model predictions, independent holdout claim, new runtime or external data. Four synthetic evaluator regressions use artificial results only to verify scoring; no quality claims. See SEMANTIC_CLASSIFICATION_EVALUATION.md for independent annotation, candidate class, representation, resource/quality and artifact decision procedure. The prior authorization does not cover this new task or different model. Maintain actual inference and recovery gates. Exact-head CI pending.

## Current wheelhouse / installed package comparison

P5 independent increment while native recovery remains gated: keep the existing offline base/server installation, CLI smoke and 100k scale workflow, bind pip v1 installation reports to the exact local wheels, SHA-256 fingerprints and declared platform pins. Reuse installed dependency and RECORD verification; compare the complete project package file set and bytes against checkout, wheel and installed environment. Report wheel names, versions, hashes and aggregate package file/asset counts, not installation report URLs or paths. No artifact/report upload, signature, complete SBOM, wheel authenticity or release. Four synthetic regression methods; exact-head native distribution and scale results pending. See DEVELOPMENT_STATUS for evidence. Reference: https://pip.pypa.io/en/stable/reference/installation-report/ .

### Exact-head evidence, PR #66

PR #66 accepted at `692906410ff1b367eecc5b8ccaa27c47799f3f1a` (CI 47882140860, 12/12; Distribution 47882140794, 2/2), merged at `4d52862046eb50a05eee6e96dab75caea624f0d8`. Linux job 146849426891 and Windows job 146849426344 verified offline exact platform dependency pins/wheel hashes, installed RECORD and all 78 project files (13 web assets) against checkout and wheel. Both completed the 100k-file/401-directory fixture with 1,000 controlled modifications, exact manifest/source bytes and delta counts 0 added, 0 missing, 1,000 metadata changed. Linux initial/final scans 6.576335/7.153666 s, peak resident 27,594,752 bytes; Windows 34.996623/38.160549 s, peak working set 29,134,848 bytes. Observed wheel SHA-256 Linux f391845da648899e84cbdaa01bddc6b2c0b1c5ebb9bd20b7c23250f2bd86c9a2, Windows 300d6c62e02a6fc6c53120c8e2ac13f307316a541fed541ee5307a9c1e8c0676. Package bytes differ across checkouts (Linux 950,262; Windows 967,776); exact local source/wheel/installed comparisons passed, not cross-platform reproducibility. No full SBOM, artifact authenticity or release.

## Actual installed audit server startup and session smoke

This increment replaces import-only confidence in the installed audit server with an actual isolated-interpreter CLI startup in the existing distribution job on both OS. A fresh ephemeral synthetic token, direct loopback HTTP on an available port, exact installed shell and ten served asset byte comparisons, host/origin/anonymous/CSRF refusals, session login/config/report/search/logout/revocation, fixed-demo before/after fingerprint, bounded startup/HTTP requests and child termination/reaping. The setup server is still covered by ordinary tests and installed imports, not this actual launch check. No browser-rendering, human acceptance, native isolation, authentication-strength certification, artifact publication or release claim. No new dependency/job; no external HTTP or real data; credentials, responses and child output not logged. Exact-head CI and Distribution checks pending.

### Exact-head evidence, PR #68

PR #68 accepted at `3082b3ccee2ac305e7cf4e00f323ab87730cd6da` (CI 47892315100, 12/12; Distribution 47892315094, 2/2), merged at `0bf7ba73c1357aef2d4986cfb4a9e049628625bd`. Linux job 146885559043 and Windows job 146885559900 independently reported verified actual installed audit CLI loopback startup, 11 served resources, session lifecycle, unchanged fixed-demo fingerprint and reaped child. Both completed the 100k-file checkpoint. No human acceptance, setup-server actual launch, release or source operation.

## Current installed historical review journey (2026-12-13)

Extend the existing installed loopback smoke to exercise the exact fictional review lifecycle and scoped positive findings through the wheel, including explicit confirmation/CSRF refusals and stale correction refusal. Check historical-only flags, separate folder scope, immutable history and unchanged source bytes, then existing session revocation and child cleanup. No additional job, dependency, network endpoint, product authority or artifact publishing. The existing path-filtered distribution workflow reruns its clean offline installation and 100k scale evidence. Exact-head results pending. This does not replace independent operator acceptance or native execution proof.

### Exact-head evidence, PR #149

Head 738ed8674ad9f928618f761194da424cace3916b, CI 49141541374 (13/13), distribution 49141541392 (2/2), integrated at 09ad610e8a6bc871caea9ec6977be1ca64802bc2. Linux job 151167396059 wheel SHA-256 0661e0638cb955b6e86c8f6eb3fd408002892cf781d4fb6e0c5a2ebee3adb91f; Windows job 151167396292 wheel SHA-256 465d40e048ae7d2072b1621f16b06e95f1b13ba195475774c6ea6f80cde7e4f3. Both verified 13 installed assets, scoped review and correction, session lifecycle, unchanged source fingerprint, 20 exact inventory cases (8 exact refusals), 276 family pairs and 100,000-file scale. Build fingerprints are not authenticity or reproducibility proof. No human acceptance, native Windows execution, or release.
