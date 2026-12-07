# Remaining delivery gates (revision 2.28, 2026-12-07)

This is the current delivery order, not a release authorization or percentage estimate. The detailed FR-01–22 evidence and historical checkpoints remain in PRODUCT_ACCEPTANCE_REVIEW.md. "Engineering available" means a restricted implementation exists, not independent product acceptance.

## Narrow local pilot

| Deliverable | Current evidence | Remaining exit evidence / dependency |
|---|---|---|
| P1: usable model-free auditor (L1/U2) | Installed wheel, bounded scan, evidence, query/organization UI, immutable drafts and blocked inspection; maintainer's partial synthetic screenshots | One independent end-to-end clean-install journey with source manifest/byte comparison, usability/accessibility findings and explicit completed/skipped steps. Fix concrete findings; no repeated mandatory feedback after every PR. |
| P2: recovery (L2) | Pure admission evaluator; candidate architecture; existing fixed fictional byte rehearsal and SQLite state backup | Agree specific generated-only persistence/retention/isolation/metadata and limits, implement bounded native backup and isolated restore, independently verify bytes, required native metadata, interruption/durability and denial on Windows/Linux. L2 design alone is not recovery. |
| P3: reversible execution (L3) | Historical draft and dependency coverage, bounded portable name observations, hypothetical ordering, native access observations, fixed fictional interruption/rollback | After P2, support one narrow same-volume regular-file operation on an explicitly authorized disposable static copy; exact plan and principal binding, actual effective rights, supported dependency completeness, preflight rechecks, durable intent and postconditions, verified rollback without overwriting later changes. Keep unsupported cases blocked. |
| P4: useful intelligence (L4) | Bilingual deterministic queries, approved taxonomy, folder/reference suggestions; development benchmark; fixed semantic review packet and offline scorer | Independent frozen holdout, meaningful quality/review-cost comparison, exact authorized runtime/artifact research if warranted. Optional semantic model adoption only if results justify it. Production inference needs separate trusted admission, rights, representation, revocation and isolation. |
| P5: distribution (G) | Offline installed-wheel and 100k-file checkpoint, startup token option | Simplify clean installation/launch, verify supported package/runtime profiles, provenance/SBOM, licensing/security, independent localization/accessibility. Recheck installed build before release. |
| P6: pilot readiness | No release acceptance | Review P1–P5 against explicitly agreed pilot scope, residual limitations and actual operator evidence. No automatic release or source write grant. |

P2 and P3 are the critical path to a reorganizer rather than an auditor. They are substantial implementation and native verification tasks, not two small PRs. P1/P4/P5 can proceed independently within existing read-only and research boundaries. The preceding full L1 acceptance remains required for actual product/operation acceptance. No credible calendar duration or aggregate completion percentage follows from test or PR counts.

## Decisions for the critical path

Prepare a single bounded generated-only recovery proposal for maintainer review before implementing generalized backup. Proposed limits for discussion, not approved: at most 32 regular single-link files, 16 MiB per file, 64 MiB total, trusted static local volume, non-elevated principal, two new private isolated directories outside source and state. No actual user files, network filesystem, junction/reparse/symlink/hardlink, overwrite, automatic deletion or active state replacement. Define retention owner and duration, native supported metadata classes and explicit refusal of unsupported required classes; Windows/Linux durability and failure matrix remain to be agreed. A resource limit is not a hard I/O timeout. Do not silently downgrade metadata. Actual backup code waits for agreement on this specific profile; continue independently justified non-writing work.

The separate semantic experiment decision must bind the exact dataset, labels, candidate/runtime/weight/license/provenance, hardware/budget, isolation and predeclared quality gates. The public sixteen-case development packet is not an independent holdout; no new model download is authorized. The prior Qwen credential experiment is not a standing authorization.

## Full product beyond local pilot

L5 live read-first Graph/Drive inventory on authorized test tenants; verified native identity/rights/change tokens and governed retrieval/collections; secure enterprise deployment; broader document/reference/PII/version support; separately approved hybrid dispatch and real budget controls; governed export, lifecycle/retention/archive/activation; million-file scale on suitable infrastructure; final provenance/security/license/accessibility and release acceptance. Do not imply that these are completed by offline prototypes, synthetic benchmarks or the pilot.

Next bounded implementation: finish concrete U2 discovery friction and close actual CI gaps, then prefer preparation for the critical-path recovery decision over further heuristic or mock proliferation. Do not invent authority from a generic continue request.

PR #50 accepted at 442b945430a5f69e3d4b4c3620b60de0b25e5916 (CI 47852457139, 12/12; synthetic research 47852457110, 6/6), merged at f6948cdcc8613fb5f3407b32c91ad046d0feac06. Linux 146744447165 and Windows 146744447029 discovered 451 core tests, passed all four semantic evaluator regressions and all six startup regressions after server-extra installation, closing the previous coverage gap. Browser 146744446990 passed 21 tests. No actual model predictions or independent holdout acceptance.

## Recovery proposal and preflight readiness

U2/L3a: expose the existing blocked preflight's six global unverified conditions and selected logical bytes in a localized summary, followed by every per-operation blocker already returned by the service. No new probes, permissions or source reads; reject unexpected positive global flags or invalid per-operation blocker arrays rather than displaying a misleading result. The selected logical bytes are historical, not storage capacity or backup size. The proposed L2 generated-only experiment is documented separately with explicit limits, private retention, platform metadata and acceptance sequence; not approved or implemented. Exact-head CI pending.

See [L2_GENERATED_RECOVERY_PROPOSAL.md](L2_GENERATED_RECOVERY_PROPOSAL.md).

PR #51 accepted at 2e6308d9029a94b88a3b17be424cc4828fd0de08 (CI 47853423527, 12/12; synthetic research 47853423563, 6/6), merged at 9a04415f4201d09fbdba2d08b23b0891d7393e05. Browser 146747850669 passed 21 tests including the classification shortcut and plan scope cleanup journey. No independent L1 acceptance or backup authorization.

## L2b generated-only manifest and native prerequisite observations

The maintainer explicitly approved the generated-only L2b proposal on 2026-12-07, including its scope, numerical limits, isolated private persistence and test-lifetime retention. This does not approve any real documents, source mutation, general CLI/API backup, L3 or release. PR #52 integrated at `4ee22ef00b7b9a24162486b5da01e3edb69b6f7c` after exact-head CI 47855860081 (12/12) and synthetic research 47855860034 (6/6); browser 146756510567 passed 21/21.

First L2b increment: `generated_recovery.py` binds the approved count/size/depth/time limits, portable nonambiguous relative paths, independent expected fixture byte digests, source revision digests, exact opaque context and destination bindings to an immutable canonical manifest. Recompute the manifest for exact review binding; this is not authenticated authority. Linux checks actual pre-opened descriptors for regular single-link source, read-only handle and mount, revision, sparse/layout and additional xattr observations; private parent identity, native process create-access observation and absent fixed child. No source bytes read, no new output or persisted manifest, no API/CLI, no external traffic or dependencies. Native path provenance, disjointness, source mount setup, ACL reconstruction, file flags, capacity, durable publication and Windows native evidence remain open. Linux and Windows core tests exercise limits, changed bindings and explicit platform abstention; the Linux-specific cases use synthetic writable temporary directories and deliberately cannot positively admit them. No positive native acceptance or recovery success is claimed. Exact-head CI pending.

Next: complete independently enforced generated-only source and destination scope/identity checks, bounded native metadata/rights/capacity observations and a non-elevated native experiment harness. Then implement exclusive backup streaming, durable incomplete/verified state and separately confirmed isolated restore per L2 acceptance design. No additional maintainer scope approval is needed for this specific approved profile; all native evidence and L1 gates still apply.
