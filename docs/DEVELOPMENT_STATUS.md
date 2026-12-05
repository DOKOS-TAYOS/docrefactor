# Development status

Version 0.1.0a1, foundation and partial deterministic audit. Initial repository was empty. This increment introduces a dependency-free CLI runtime, strict TOML, CLI, SQLite schema, metadata scanner, summary reports and synthetic fixtures.

## Acceptance matrix

| Requirement | State |
| --- | --- |
| FR-01/02 | Partial: explicit roots and read-only metadata audit of trusted copies; optional local browser source selection; no filesystem picker or provider integration. |
| FR-03/04 | Partial: metadata, path-based stable IDs, history, bounds and coverage issues; durable checkpoint/resume/cancel CLI; completed-snapshot metadata reconciliation; no ACL, full inventory hashing, rename continuity or IO-optimized incremental scanning. |
| FR-05/06 | Partial: scope and aggregate report; CLI scan exclusions and bounded tree/search; local browser navigation/search; no restrictions editor. |
| FR-07 | Partial: explicit bounded sibling equality with SHA-256 and byte comparison; no ACL/reference clearance or removal. |
| FR-08–19 | Not implemented. No AI, transfer, execution or corpus export. |
| FR-20/21/22 | Partial: CLI, config, MIT, synthetic demo and CI definition; optional single-operator authenticated bilingual local browser preview; no enterprise auth, full telemetry or deployment acceptance. |

## Validation

Foundation CI at 836ee1b7edd620da5eeb4285b067fbfb4432f523, run 47456167153: all four Linux/Windows Python 3.11/3.12 jobs passed installation, 11 baseline tests and CLI smoke after correcting Windows test handle cleanup. Scope/navigation commit 695a257e9a868d1b6a24835bcf3d3a2bbdb582f5, run 47456458893: four matrix jobs passed 15 tests and CLI smoke. Sibling equality commit a7e11a12831c0b680790c75ba40caca7199e16b0, run 47456701425: all four matrix jobs passed 22 tests and CLI smoke including equality. Optional web commit cb61be069c98edf68603c2e78d94f184514a9e83, run 47457408187: four matrix jobs passed baseline CLI, dependency consistency and six API boundary tests. Browser and session cleanup validated at e84679e7c883d6203c16005314461fe996c42dec, run 47457825532: all five jobs passed, including the four CLI/API matrix jobs and Chromium end-to-end smoke on Ubuntu 24.04. The first browser run failed during Playwright installation because Ubuntu 26.04 was unsupported by the pinned version; pinning the runner to Ubuntu 24.04 corrected the infrastructure failure. This evidence covers the tested code commit; subsequent documentation-only changes require their own head checks. The exact branch-head CI results must be checked before merging; no local checkout or execution was available when publishing this increment (DNS unavailable). No production or live provider tests. Schema v3 commits durable scan checkpoints; an interruption rolls back only the uncommitted checkpoint. Checkpoint commit e8dad6fdc29dc34459f7c7879c369cda6494cc35: PR run 47498640980 passed all five jobs. Push run 47498637500 had one Windows 3.12 sibling-equality failure (partial instead of completed); the same SHA passed on the PR run. Exact cause not established; improve diagnostic assertions, do not relax revision checks. Added actual subprocess interruption and snapshot reconciliation tests; fresh CI required. No guarantee against malicious concurrent filesystem changes. Access permissions, sensitive metadata protection, local filesystem selection and read-only mounts are operator prerequisites.

Next increment: add full operation-specific restrictions, IO-optimized incremental scanning, full ACL/reference evaluation, job controls in the web UI, authenticated multi-user UI and further browser coverage. Preserve no-egress/no-write default. Record exact CI commit and results in PR evidence; do not label this release production-ready.
