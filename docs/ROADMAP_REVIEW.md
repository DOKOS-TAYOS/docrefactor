# Roadmap acceptance review and corrected delivery order

Review date: 2026-12-05. Code baseline: `1036dae63d1d19026ebaf93eae2be7f369b689e2` on `development/foundation`, PR #1. Compared implementation and current CI with the original development handoff's functional requirements, architecture, privacy/recovery contracts, roadmap, acceptance criteria, deployment and decision register. This review is a development assessment, not a comprehensive code/security audit, release or change of product scope.

## Assessment

The product architecture remains aligned: local-first modular Python, SQLite, optional FastAPI/Pydantic, no mandatory runtime dependencies, synthetic-only validation, explicitly scoped read-only analysis, conservative unknown/partial coverage and no automatic authorization. The current implementation is a useful audit preview. It is not the intended complete AI-assisted document refactoring product. Functional breadth progressed faster than phase-exit evidence; no later phase is considered accepted merely because a feature, table or endpoint exists.

| Original phase | Actual implementation/evidence | Missing exit evidence / disposition |
|---|---|---|
| 0 Foundations | MIT package, strict config, demo, migrations, Linux/Windows install/smoke, explicit no-write/no-model default; CI and threat contracts. | Baseline preview gate demonstrated. Harden dependency/upgrade and telemetry contracts as part of ongoing foundation work; not a production release. |
| 1 Deterministic audit | Metadata inventory, bounded checkpoints/resume, filters, sibling byte equality, permission observations, report/tree/browser, complete-snapshot reconciliation and materialized comparison. New 1,000-file integration checks manifest, bytes and 100 modified files. | No true provider/token-based incremental scan; fresh per-item metadata remains. Root picker only selects configured roots. Effective ACL/share access, alias/rename identity, network interruption, complete restriction types, persistent diagnostics and directory-scale acceptance still incomplete. Duplicate removal remains blocked. Exit not met. |
| 2 Local intelligence | Explicit TXT/Markdown/partial OOXML/PDF, process isolation with Linux resource caps, heuristic findings, conservative reviewed sensitivity, partial references and version candidates/selection. | No native parser sandbox, robust bulk/chunked extraction or OCR; 1 MiB cap, PDF Linux-only, limited reference extraction, no full dependency coverage, no measured privacy/family precision/recall, no local LLM adapter or mock acceptance. No owner-verified version archive (execution deferred). Exit not met. |
| 3 Context/chat | Versioned operator declarations, seven guided topics, fixed bilingual metadata tools, tables, authenticated browser. | Finite grammar, not natural-language reasoning; no typed model orchestration, taxonomy/templates, graph/chart/Markdown outputs or safe plan proposals. Context scope changes require re-entry, effective ACL not evaluated. Exit not met. |
| 4 Hybrid | Cloud/model disabled; future contracts documented. | No gateway, exact projection consent, payload/usage audit, budget or reservation ledger, provider mock or trusted endpoint integration. Not started. |
| 5 Planning | Read-only observed inventory comparison and family designation; these are not plan revisions. | No approved taxonomy, operation graph, two synchronized original/proposed trees, simulation, reference rewrite validation or exact plan approval. Not started. |
| 6 Reversible execution | Source writes intentionally disabled. | No executor, verified backups, durable intent journal, crash reconciliation or rollback. Not started. |
| 7 Enterprise sources | Configured native local paths; mounted paths are a proposed use case. | No native SharePoint/Drive adapters, provider capabilities, live acceptance or verified SMB semantics. Not started. |
| 8 AI readiness | Conservative labels and local evidence are prerequisites only. | No purpose-bound collections, rights/ACL-aware eligibility, manifests, revalidation or governed export. Not started. |
| 9 Industrialization | Windows/Linux CI, dependency pins, browser tests and initial scale harness. | No supported packaging/container profile, 10k demo evidence, 100k/1M scale, model evaluation, complete threat/SBOM/vulnerability review, accessibility or operator acceptance. Not started as a release gate. |

Evidence inspected: `core.py`, `jobs.py`, `inventory.py`, `query.py`, `reconcile.py`, `storage.py`, `duplicates.py`, `permissions.py`, `extraction.py`, `analytics.py`, `organization.py`, `server.py`, browser assets, CI workflow and dependency manifest/notices. Security limitations are also explicit in SECURITY.md. CI validates specified synthetic tests, not live permissions or arbitrary hostile inputs.

## Deviations and engineering decisions

- Incremental means different things: ancestor checks and materialized differences optimize traversal overhead and repeated queries, but not source change discovery. Do not present them as delta-only scans or reuse a file's content evidence based solely on timestamp/size. Maintain the conservative full scan fallback; pursue trustworthy provider change tokens or explicit known-change inputs with clear coverage.
- The handoff proposed TypeScript and pytest; current static JavaScript and unittest are deliberate simpler choices. No requirement to rewrite working code solely for stack conformity. However the single browser script is 835 lines, server module 588 lines and one Chromium journey covers many independent flows. Before significant new UI/model work, separate browser modules and independent acceptance tests; introduce type/lint tooling where it improves reliability. Keep the public API stable.
- Standard-library format adapters and optional pypdf are useful bounded baselines, not a replacement for the proposed commodity-library evaluation. Compare MarkItDown and dedicated Office/NER/secret/reference tools on the same fixtures, review exact artifacts, licenses and transitive dependencies before adoption, prefer reuse when it improves coverage/maintenance. No model weights or third-party private code incorporated. Existing dependency pins and pip check are not a full SBOM or security audit.
- Native ACL observations are not effective access checks. Scope rules and local operator authentication do not establish enterprise identity/authorization. The trusted static-copy limitation is material; no use on live enterprise trees or untrusted documents until corresponding security boundaries and deployment acceptance exist.
- Context notes are local operator declarations and do not authorize actions. Scope digest currently includes scan limits and restrictions; a change hides old context. Add explicit scoped migration/reapproval, not automatic carry-over. Retention and safe state backup/restore remain missing; historical data (including withdrawn notes) are sensitive.
- At the reviewed code SHA, PR #1 contained 43 commits and 55 changed files, all unmerged. Small commits are good; a single increasingly large PR makes review/integration difficult. Request explicit authorization to integrate a reviewed preview baseline (not a release), then use separate vertical PRs with fresh exact-head checks. No forced merge or bypass.

## Measured scale evidence

Code SHA above, push run [47519553774](https://github.com/DOKOS-TAYOS/docrefactor/actions/runs/47519553774) and PR run [47519557783](https://github.com/DOKOS-TAYOS/docrefactor/actions/runs/47519557783). Both five-job matrices passed. 124 distinct tests: 106 core (including two optional Linux PDF tests), 17 API, one Chromium end-to-end. The base install executed 104 core on Linux, 103 on Windows. The separate scale command passed on both Python 3.12 runners in each workflow. Seed 20261204, 1,000 files + 23 directories, 100 controlled modifications, 34,790 final logical bytes, four logical CPUs. Linux Python 3.12.16/SQLite 3.46.1; Windows Server 2025 Python 3.12.10/SQLite 3.49.1. All four samples verified the manifest, source bytes, exact modified paths and equal dynamic/materialized delta results. All had 989 ancestor cache hits, 67 validation calls (including 33 final checks), zero fallbacks.

| Measured stage (seconds) | Linux push / PR | Windows push / PR |
|---|---:|---:|
| Initial scan | 0.147248 / 0.089515 | 0.212389 / 0.086470 |
| Unchanged rescan | 0.152819 / 0.092366 | 0.246487 / 0.093772 |
| Modified rescan | 0.161920 / 0.200679 | 0.265969 / 0.106447 |
| Dynamic delta, all 5 pages | 0.027854 / 0.018622 | 0.033673 / 0.020120 |
| Materialize delta | 0.009407 / 0.007008 | 0.011837 / 0.006996 |
| Materialized delta, all 5 pages | 0.003655 / 0.002499 | 0.004778 / 0.002764 |
| DB bytes (three scans + delta) | 2,072,576 / 2,072,576 | 2,088,960 / 2,076,672 |

Two samples per OS, uncontrolled cache and CI hardware/storage variability, extremely small synthetic files, no memory/IO throughput/ACL/full metadata fidelity measurement. Repeated comparison pages were approximately seven to eight times faster in these four observations, excluding the one-time materialization cost. This is not a claim about scan acceleration, production performance or network storage. The new benchmark command supports up to 10,000 files; 10k, 100k and 1M scale have not been accepted.

## Revised delivery sequence (development priority, not a new product specification)

Keep FR-01–22 and hard privacy/recovery gates unchanged. Future batches should close acceptance gaps instead of adding unrelated screens while foundational gates remain open.

| Priority | Next coherent deliverable | Required evidence before claiming it complete |
|---|---|---|
| A. Stabilize preview | Review baseline PR, explicit integration decision, state backup/upgrade/restore and retention design, sanitized diagnostic/job events; split browser/API responsibilities and independent tests as complexity requires. | Repeatable clean install/upgrade, recovery and negative tests; dependency/license/SBOM checks; bounded logs; no real data or egress. |
| B. Close audit gaps | Dedicated validated local source picker; scope/identity and ACL capability contract, robust path boundaries and trusted change-token/explicit-delta design with full-scan fallback; 10k synthetic demo, larger offline benchmark path. | Ground-truth path/coverage/byte/metadata cases, interruption and policy tests, resource measurements, explicit unsupported capabilities. No source mutation. |
| C. Complete local intelligence | Bounded resumable bulk extraction, verified adapter comparison, stronger OS isolation; reference/format coverage and privacy/family gold corpus; trusted local model adapter with synthetic mocked integration before any real endpoint/model test. | Format and locale coverage, false negatives/precision/recall and abstention, resource caps, no external traffic, model-tool injection tests. Real model benchmarking separately when available/authorized. |
| D. Complete organization and chat | Approved taxonomy and naming templates, explicit context migration, typed read-only tools, better bounded/paginated analytics, sanitized outputs and local conversational reasoning. | User can ask natural-language scoped questions and edit organization data; every tool checked; unsupported intent abstains; no arbitrary commands, SQL writes, implicit approvals or unauthorized retrieval. |
| E. Read-only planning plus gateway contracts | Immutable plan revisions, original/proposed trees, dry-run collision/permission/reference validation and approval binding. Implement deterministic egress projection/gateway/budget with mocks before any optional external inference; these independent tracks need not block model-free plan preview on an external provider. | Source unchanged, hard blocks for unknown permissions/dependencies, exact digest invalidation. Mock outbound payloads and budget concurrency/restart/unknown billing, zero requests when disabled, no fallback. |
| F. Execution, enterprise and corpus | Only after applicable gates, isolated executor on synthetic/copy tree with tested recovery; provider-specific read then write, governed collections/export separately. | Fault injection and verified rollback; real authorized provider acceptance; purpose-specific manifest/rights/revocation. No permanent deletion or live apply without explicit permission. |
| G. Release | Packaging, security/accessibility/license/scale/model-quality and operator acceptance. | Release criteria met and verified on exact artifacts; no 1.0 or production claim earlier. |

The ordering adjustment is to prioritize closing phases 1–3, and to make the optional paid/cloud implementation independent of the model-free planning milestone (while keeping the gateway mandatory before any egress). No existing safety boundary is relaxed. The next development batch should focus on the local foundation/audit gate, not speculative cloud providers or executor implementation.

## Pre-alpha integration boundary

See [PRE_ALPHA_ACCEPTANCE.md](PRE_ALPHA_ACCEPTANCE.md) for the restricted development integration candidate, exact-head gates, explicitly deferred production/feature blockers, and next B milestone. This supplements the review rather than superseding FR-01–22. Priority A implementation has addressed its initial local recovery, modularization, diagnostics, negative browser tests and dependency validation deliverables; integration remains a maintainer decision. Full production security, state activation and retention deletion remain blocked.

## Priority B scale acceptance (varied 10k synthetic case)

Code `1a2434bdc85c420cf89ba24ee75752fe1bfe4f4f`, push [47551017177](https://github.com/DOKOS-TAYOS/docrefactor/actions/runs/47551017177) and PR [47551020520](https://github.com/DOKOS-TAYOS/docrefactor/actions/runs/47551020520): ten jobs each passed. Four samples, each 10,000 files, 51 directories including root, 1,000 modifications, 43,687,000 logical bytes after modifications; five size classes (64, 256, 1,024, 4,096, 16,384 bytes), Unicode names, text extensions and wide directories. Manifest, all source bytes and dynamic/materialized delta equality verified. All four runs had zero fallback checkpoints. No cold-cache control, peak-memory measurements, real complex formats, live enterprise sources or 100k/1M acceptance.

| Stage (seconds) | Linux push / PR | Windows push / PR |
|---|---:|---:|
| Initial scan | 1.485175 / 1.035096 | 1.595279 / 2.060298 |
| Unchanged rescan | 1.512244 / 1.036522 | 1.922006 / 2.477044 |
| Modified rescan | 1.556192 / 1.053077 | 2.070772 / 2.671253 |
| Dynamic delta, all 50 pages | 2.378904 / 2.028846 | 2.705224 / 3.243464 |
| Materialize delta | 0.067668 / 0.055475 | 0.075941 / 0.092890 |
| Materialized delta, all 50 pages | 0.041116 / 0.032287 | 0.040002 / 0.049053 |
| DB bytes (three scans + delta) | 18,575,360 / 18,677,760 | 18,849,792 / 18,849,792 |

The 10k synthetic file target is demonstrated; the full audit exit is not met. CLI new-workspace source selection and recorded-root comparison safeguards are initial increments, not enterprise identity or effective access assurance. Subsequent changes must continue to respect the original gates.

## Revision 2 delivery plan

[DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) revision 2.0 is the current execution sequence and resumption checkpoint. This file remains the historical first review and benchmark evidence. Revision 2 preserves the architecture and owner requirements, recognizes the completed restricted preview consolidation and varied 10k acceptance, separates targeted change hints from trusted incremental discovery, and makes B1–B3 and C evaluation explicit. No merge or deployment authorization implied.
