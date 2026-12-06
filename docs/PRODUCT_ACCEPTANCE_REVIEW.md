# Product acceptance review: after six engineering checkpoints

Reviewed against PRODUCT_SPECIFICATION.md at main 7fc58d4da50912db1f8a62cced6a4663f303fc4f, 2026-12-06. PR #15 accepted at c519d34e612fcae929f341ec71951f637832ec58 (ordinary push 47671185739, PR 47671191110; distribution push 47671185725, PR 47671191123; 40/40 jobs). Merged at 7fc58d4da50912db1f8a62cced6a4663f303fc4f. All four distribution jobs installed the base and optional server wheels offline, checked 13 packaged web assets and completed the 100k-file benchmark. See DISTRIBUTION_ACCEPTANCE.md for measured evidence. This accepts the restricted installed-wheel and 100k synthetic checkpoint, not a release.

This is a requirements/evidence review of the current README, plan, acceptance and applicable contracts, not an exhaustive source/security audit. A restricted feature is not a phase exit. All original requirements and safety gates are retained.

| Requirement | Delivered evidence | Remaining functional acceptance |
|---|---|---|
| FR-01 | CLI and separate authenticated setup select explicitly authorized local roots; observed identities, overlap checks | Native picker/usability; SMB, native identities and complete alias/overlap semantics |
| FR-02 | Read-only audit, explicit bounded byte reads; synthetic rehearsal writes only its own fixture | Independently operated prepared copy under enforced OS read-only access, concurrent/hostile-source assurance |
| FR-03 | Paginated inventory, path IDs, revision observations, coverage issues, native ACL/owner observation | Effective rights/share permissions, stable native identity, supported completeness in real stores |
| FR-04 | Durable scan checkpoints, comparison/materialization, explicit path hints, boundary fixtures | Trusted native change discovery, network interruption/concurrency acceptance, rename continuity |
| FR-05 | Deny-only rules, managed digest approval, exact/subtree/extension/substring/glob/bounded regex and size | Content MIME and ACL/tag/dependency predicates with complete fresh evidence; dedicated editor acceptance |
| FR-06 | Tree/search, scoped reports/issues, historical reconciliation and sibling evidence | Governed report export beyond local JSON/stdout, operator acceptance of filters and reporting |
| FR-07 | Exact same-directory bounded equality, stale/hardlink abstention | Effective rights, inbound references, keep/retire workflow, verified quarantine/recovery |
| FR-08 | Candidate families, human designation, byte/lexical comparison | Verified owner role/native history, quality acceptance and recoverable configurable archive |
| FR-09 | Bounded TXT/Markdown/OOXML and Linux PDF extraction, stored limited graph, durable batches | Broader formats, reference resolution and validated patch adapters; host isolation, complete inbound coverage |
| FR-10 | Conservative heuristic signals, S2–S4 revision-bound human review, synthetic comparisons | Broader PII/secret/locale/format coverage, NER, native labels, review cost and false negatives |
| FR-11 | Offline fictional gateway, consent, budget reservations/settlement, cache, revocation tests | Trusted workspace projection, actor/provider grants, real dispatch and actual billing acceptance; default zero |
| FR-12 | Versioned guided declarations, categories/provenance, explicit re-entry | Real conversational onboarding and independent user acceptance |
| FR-13 | Finite bilingual scoped query grammar, validated table/chart/graph/Markdown, no arbitrary execution | Actual natural language/model orchestration, secure retrieval and operator acceptance |
| FR-14 | Approved extension taxonomy, naming assessment, deterministic candidate placement; explicit per-candidate filename edits accepted | Rich naming/placement rules, calibrated local model suggestions and meaningful minimal-move optimization |
| FR-15 | Immutable blocked drafts, exclusions, paired paginated historical tree/search | General editing and executable operation status tied to immutable plan and approvals |
| FR-16 | Historical digest-bound draft and explicit live metadata inspection | Complete live dry-run of permissions, dependencies, storage, collisions, recovery and independent execution approval |
| FR-17 | Fixed fictional move/rollback with actual process interruption and restart tests | General independent narrow executor, rights, metadata preservation, durable directory operations, verified backup and rollback on authorized copy; no permanent deletion |
| FR-18 | Bounded offline Graph/Drive metadata protocol adapters | OAuth, real read inventory, effective ACL/history/change tokens, separate principals, conditional writes and live tenant evidence |
| FR-19 | Real historical inventory collection assessment, purpose separation, all items blocked | Positive native rights/purpose grant, complete evidence, actual virtual membership/retrieval, revalidation/revocation, separately approved export |
| FR-20 | Python 3.11/3.12 CI, installed wheel and server extra offline, model-free CLI/web | Supported native installer/container profile, trusted local runtime CPU/GPU, deployment isolation and usability |
| FR-21 | Sanitized events, resumable jobs, bounded diagnostics, retention assessment, 10k/100k measurements and fictional budget ledger | Real cost ledger, complete progress/retention authority, safe activation/deletion, 1M scale and operator acceptance |
| FR-22 | MIT, exact dependency pins/notice/RECORD checks, point-in-time OSV, bilingual UI and synthetic CI | Complete artifact provenance/SBOM/license/security review, accessibility and independent bilingual guide/operator acceptance |

## Decision and next work

Review all 22 requirements in PRODUCT_ACCEPTANCE_REVIEW.md. The six delivery packages have engineering checkpoints, not complete product functionality. Next prioritize an independently operated local model-free audit/reorganization preview on a prepared static copy, without applying changes; use the bilingual guide and collect explicit operator feedback. Address concrete usability, coverage and performance defects before adding abstractions. In parallel, prepare explicit acceptance decisions for native effective rights and supported dependency/metadata/recovery evidence (before real F1), a reviewed local model/runtime (before C2d), and separate authorized test tenants (before F2 live); no credential collection, actual inference or source writes by default. Keep 1M scale and native/container installation, supply chain, accessibility and operator acceptance as open release gates. Do not equate synthetic rehearsals with live capability. No further mock-only feature packages unless a specific missing acceptance test justifies them.

The current single-operator loopback preview is useful for audit and preparation of blocked historical drafts on fictional or explicitly prepared trusted static read-only copies. It is not yet a document reorganization executor, local LLM application, enterprise connector service or AI corpus exporter. No release, live provider, paid inference, source mutation, recovered-state activation, retention deletion or export authorization follows from this review.

For operator steps see OPERATOR_GUIDE_ES.md and README.md. For precise gates use NATIVE_PATH_AND_ACL_CAPABILITIES.md, POLICY_EVIDENCE_CONTRACT.md, C1_CHECKPOINT.md, LOCAL_INFERENCE_CONTRACT.md, PLACEMENT_CONTRACT.md, FUTURE_SECURITY_CONTRACTS.md, ENTERPRISE_CONNECTOR_CONTRACT.md, COLLECTION_CONTRACT.md, STATE_RECOVERY_AND_RETENTION.md and DISTRIBUTION_ACCEPTANCE.md. For the next implementation read exact source/tests for the selected defect or feature; the ledger is not a substitute.

2026-12-06: PR #19 accepted (see DEVELOPMENT_STATUS.md). A separate C2d CPU experiment is now explicitly authorized, not real-workspace inference or adoption. See LOCAL_MODEL_EVALUATION.md for the limited experiment and pending evidence.
