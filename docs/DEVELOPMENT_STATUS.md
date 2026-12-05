# Development status

Version 0.1.0a1, foundation and partial deterministic audit. Initial repository was empty. This increment introduces a dependency-free runtime, strict TOML, CLI, SQLite schema, metadata scanner, summary reports and synthetic fixtures.

## Acceptance matrix

| Requirement | State |
| --- | --- |
| FR-01/02 | Partial: explicit roots and read-only metadata audit of trusted copies; no UI or provider integration. |
| FR-03/04 | Partial: metadata, path-based stable IDs, history, bounds and coverage issues; no ACL, hashing, incremental reconciliation or resume. |
| FR-05/06 | Partial: scope and aggregate report; no restrictions editor, lazy tree or search. |
| FR-07 | Not implemented: no duplicate claims or deletion. |
| FR-08–19 | Not implemented. No AI, transfer, execution or corpus export. |
| FR-20/21/22 | Partial: CLI, config, MIT, synthetic demo and CI definition; no authenticated server, full telemetry, bilingual UI or deployment acceptance. |

## Validation

Tests and CI matrix are included. The exact branch-head CI results must be checked before merging; no local checkout or execution was available when publishing this increment (DNS unavailable). No production or live provider tests. A running scan is transactional; process interruption rolls it back, not resumable. No guarantee against malicious concurrent filesystem changes. Access permissions, sensitive metadata protection, local filesystem selection and read-only mounts are operator prerequisites.

Next increment: verify CI, add deterministic per-operation restrictions and paginated tree/report, persistent job checkpoints and reconciliation, safe streaming sibling equality with revision checks, and authenticated API/UI. Preserve no-egress/no-write default. Record exact CI commit and results in PR evidence; do not label this release production-ready.
