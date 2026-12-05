# Development status

Version 0.1.0a1, foundation and partial deterministic audit. Initial repository was empty. This increment introduces a dependency-free runtime, strict TOML, CLI, SQLite schema, metadata scanner, summary reports and synthetic fixtures.

## Acceptance matrix

| Requirement | State |
| --- | --- |
| FR-01/02 | Partial: explicit roots and read-only metadata audit of trusted copies; no UI or provider integration. |
| FR-03/04 | Partial: metadata, path-based stable IDs, history, bounds and coverage issues; no ACL, full inventory hashing, incremental reconciliation or resume. |
| FR-05/06 | Partial: scope and aggregate report; CLI scan exclusions and bounded tree/search; no restrictions editor or browser UI. |
| FR-07 | Partial: explicit bounded sibling equality with SHA-256 and byte comparison; no ACL/reference clearance or removal. |
| FR-08–19 | Not implemented. No AI, transfer, execution or corpus export. |
| FR-20/21/22 | Partial: CLI, config, MIT, synthetic demo and CI definition; no authenticated server, full telemetry, bilingual UI or deployment acceptance. |

## Validation

Foundation CI at 836ee1b7edd620da5eeb4285b067fbfb4432f523, run 47456167153: all four Linux/Windows Python 3.11/3.12 jobs passed installation, 11 baseline tests and CLI smoke after correcting Windows test handle cleanup. Scope/navigation commit 695a257e9a868d1b6a24835bcf3d3a2bbdb582f5, run 47456458893: four matrix jobs passed 15 tests and CLI smoke. Sibling equality adds seven tests and requires fresh CI. The exact branch-head CI results must be checked before merging; no local checkout or execution was available when publishing this increment (DNS unavailable). No production or live provider tests. A running scan is transactional; process interruption rolls it back, not resumable. No guarantee against malicious concurrent filesystem changes. Access permissions, sensitive metadata protection, local filesystem selection and read-only mounts are operator prerequisites.

Next increment: verify CI, add full operation-specific restrictions, persistent job checkpoints and reconciliation, full ACL/reference evaluation, and authenticated API/UI. Preserve no-egress/no-write default. Record exact CI commit and results in PR evidence; do not label this release production-ready.
