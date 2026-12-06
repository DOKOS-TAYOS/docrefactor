# Product specification and acceptance roadmap

DocRefactor is a local-first, self-hosted tool to audit, understand and reorganize existing heterogeneous enterprise document stores and prepare governed AI corpora. It is not a DMS, universal DLP tool, autonomous agent, compliance certification or full backup system. Integrity, privacy and authorization are hard constraints; quality, usability, cost and maintenance follow. No mandatory paid API, license fee, GPU or model download. See DEVELOPMENT_STATUS for actual behavior and evidence; this specification contains future requirements, not implemented capabilities.

## Functional requirements

| ID | Target capability |
|---|---|
| FR-01 | Workspace, explicit source picker, multiple scoped roots, local/SMB first; native enterprise identities and overlap/alias detection. |
| FR-02 | Initial read-only copy/snapshot analysis. No source mutation from analysis, chat or startup. |
| FR-03 | Complete accessible inventory, file/dir identity, revision, metadata, ACL/owner as supported, coverage issues and omissions. |
| FR-04 | Incremental reconciliation, stable identity, bounded/resumable jobs, symlink/junction/hardlink handling, Unicode, case and path semantics, interruption and concurrent changes. |
| FR-05 | Dedicated restriction editor and preview; exact paths, subtree, extension/MIME, substring, glob, resource-bounded regex, metadata, ACL, tags, dependencies; rules separated by operation and scope. |
| FR-06 | Statistics, lazy full tree, search, filters, duplicate evidence, directory issues and local exportable reports. |
| FR-07 | Exact siblings only: size/hash/byte equality with revision, ACL and incoming-reference checks, human keep/retire choice, quarantine and recovery. Cross-directory equality informational only. |
| FR-08 | Version families and uncertainty; owner designates current rather than newest-by-default. Preserve older revisions in accessible configurable archive. |
| FR-09 | Local extraction and reference discovery with supported formats, directed edges, unresolved dependencies and original/new mapping. |
| FR-10 | Local sensitivity/PII/credential detection, coverage, evidence, labels, human review and revision-aware classification; optional authorized native labels. |
| FR-11 | Deterministic gateway for purpose/provider/representation/revision-bound egress, off by default, zero budget, no local-to-cloud fallback. |
| FR-12 | Conversational organization onboarding, facts/preferences/policies/hypotheses separated with provenance and revision. |
| FR-13 | Scoped read-only conversational analytics, document search, patterns, tables/charts/Markdown and plan proposals; no arbitrary code or SQL writes. |
| FR-14 | Taxonomy and naming suggestions combining approved templates, patterns, rules and bounded model suggestions; minimal moves and abstention. |
| FR-15 | Two synchronized lazy trees, edits, search, compare, operation status and immutable revisions. |
| FR-16 | Complete dry-run validation of collisions, permissions, dependencies, storage and recovery; strong explicit approval of exact digest and scope. |
| FR-17 | Isolated executor, durable journal, verified backup/preconditions/postconditions, conflict-aware recovery/rollback, no permanent deletion. |
| FR-18 | SharePoint/OneDrive and Drive/Workspace native connector semantics, read/write principals separated, capability and live-tenant acceptance. |
| FR-19 | Virtual AI-readiness collections and purpose-specific policy/provenance/rights, separately approved export manifests and revocation. |
| FR-20 | Easy Windows/Linux native and optional container deployment; offline model-free mode; optional CPU/GPU local inference and trusted server profile. |
| FR-21 | Structured sanitized local diagnostics, job state/progress/cancel/resume, performance and cost ledger with retention and unknown values explicit. |
| FR-22 | MIT original code, reviewed permissive dependencies, English technical docs and Spanish/English UI/guides, synthetic-only demo/CI. |

## Ordered vertical increments

0. Foundations: package, config, SQLite migrations, synthetic fixtures, CLI/CI, threat and capability contracts. Gate: clean installation and offline smoke on supported OS.
1. Deterministic audit: local copy inventory, stable IDs, filters, reports, sibling equality, durable jobs and authenticated UI. Gate: manifest/coverage matches, no source changes, path/ACL bounds, incremental/resume and browser tests.
2. Local intelligence: isolated parsers and format-specific coverage, reference edges, local privacy and version review, optional licensed llama.cpp model. Gate: unsupported/partial not cleared; no external egress; synthetic format and version fixtures.
3. Organization and chat: versioned knowledge, taxonomy, bounded scoped analytics/tools, Markdown and charts. Gate: access checks on every tool and query; no arbitrary execution or write authority.
4. Hybrid: deterministic gateway, projection/consent, budget reservations, optional cloud adapter, caches. Gate: actual mocked request payloads, concurrency/unknown billing, no fallback, zero disabled requests.
5. Planning: immutable revisions, two-tree diff/editor, path mapping and dependency validation. Gate: original unchanged, collisions/protected scopes blocked, supported references preserved in preview, approval tied to digest.
6. Reversible local execution: isolated process, tested backup, journal, quarantine and rollback on synthetic/copy tree only. Gate: fault injection at every intent/write/commit boundary, conflict-aware recovery, bytes and supported metadata verified.
7. Enterprise connectors: native IDs, ACL/history/sharing, conditional writes only where preservation/recovery verified. Gate: mocks plus separately authorized real test tenant.
8. AI readiness: purpose profiles, virtual collections, export guard and immutable manifest. Gate: unknown/restricted excluded, revocation/revalidation, provenance and separate approval.
9. Industrialization: OS/deployment packaging, resource and scale benchmarks, model quality, dependency/SBOM/vulnerability audit, accessibility, localization and operator acceptance. Gate: release readiness based on evidence, not feature names.

## Verification

Synthetic ground truth includes sibling/cross-folder equality, alias/permission differences, current-vs-newest versions, Unicode/case collisions, broken and relative/absolute/UNC references, hidden content, encrypted/corrupt formats, adversarial document text and interrupted operations. Unit corpus 10–100 items, integration target 1,000, demo target 10,000, offline scale targets 100,000/1,000,000. These are goals, not measured performance. Test OS permissions, authorization, error/coverage states, no egress, no source writes during analysis, approval invalidation, recovery and browser behavior. Measure privacy precision/recall and coverage by format/locale/class, abstention and human review effort. No claim of perfect DLP, live provider support, production readiness or invoice guarantees from mocks. Document exact commit, check and residual gaps after each increment.

## Current delivery review

The functional requirements and safety gates above remain authoritative. See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the current phase-exit assessment and delivery priorities; [ROADMAP_REVIEW.md](ROADMAP_REVIEW.md) preserves the initial review and benchmark evidence. Read-only plan preview does not require paid cloud; deterministic gateway and budget gates remain mandatory before any external inference. No relaxation of scope, privacy, authorization or recovery requirements.
