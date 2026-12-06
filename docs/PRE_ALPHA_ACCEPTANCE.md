# Pre-alpha development baseline acceptance

Candidate code: `5241f226a3107a3f090ecfcc1e65fbb2443cd62c`, branch `development/foundation`, PR #1.
Status: review candidate; not an integration authorization, production acceptance, release, or change to FR-01–22.

## Intended use and non-goals

The baseline is an engineering platform for further development on synthetic fixtures and explicitly prepared trusted static read-only copies. It is not safe for live company stores, hostile content or concurrent filesystems. It is a model-free local audit preview, not a document refactoring product ready to apply changes. See SECURITY.md and ROADMAP_REVIEW.md. No source mutation, external inference, real provider access, active backup restoration, automated retention deletion or corpus export is enabled.

## Development integration gates

| Gate | Evidence / boundary | Disposition |
|---|---|---|
| Clean installation and test matrix | Python 3.11/3.12, Linux/Windows; optional local server, Linux PDF and Chromium profiles; no mandatory runtime packages | Require successful exact-head push/PR checks |
| Inventory integrity | Synthetic manifest and byte verification, checkpoint resume and cancellation, completed-snapshot comparison, 1,000-file/100-change integration | Preview-level evidence; 10k+ and incremental change discovery remain B gates |
| Authorization and privacy | Explicit read confirmations, operation-specific denials, scoped state, no external inference or write authority, conservative unknown/partial coverage, single-operator loopback | Preview-level only; no effective ACL or hostile-path assurance |
| Browser/session | Modular UI, same-origin asset allowlist, CSRF, cancellation and scoped cleanup; stale evidence/policy negative scenarios | Require exact-head browser checks; no proactive cross-tab revocation |
| State and migration | Verified private snapshots, non-activating recovery staging, actual historical v10→v11 rehearsal preserving 17 prior tables | Preview-level evidence; no live activation or secure deletion |
| Dependencies | Exact pins and isolated dependency closure, notice hashes, installed RECORD digest-bearing file verification, pinned actions, CI-only OSV checks | Require current successful CI; wheel authenticity and full component SBOM remain separate |
| Documentation | README and security limitations, actual evidence and roadmap, explicit deferrals | Require exact-head review; do not market as production-ready |
| Integration authority | PR #1 remains open, no protected-branch bypass | Explicit maintainer authorization and final review of exact head are still required |

No automatic phase completion follows from passing CI. Reviewers must check scope, changes, security limitations and test evidence; this is not a comprehensive line-by-line code/security audit. A development merge would consolidate the reviewed code in main, not publish or distribute a release. Do not tag 1.0 or deploy to live data. Subsequent implementation should use focused PRs.

## Deferred capabilities and hard blockers

Deferral means they do not have to be implemented merely to continue development on the restricted preview, not that they are optional for the feature or production acceptance. The original safety requirements stay unchanged.

| Capability/gap | Required before |
|---|---|
| Authenticity/provenance of selected wheels/builds, complete OS/native/browser/action SBOM and security/license review | Shipping or distributing trusted deployment artifacts; any claim of supply-chain assurance |
| Independent policy/revocation anchor and durable recovery switch | Activating any recovered state; must fail closed on missing freshness/authority |
| Retention authority, legal/operational holds, dependency validation and recovery | Deleting retained state, including evidence/context or backup lifecycle; no secure-erasure claim |
| Broader populated historical migration and compatibility fixtures | Claiming supported older-schema upgrades beyond validated v10→v11 |
| Dedicated source selection, scope identity, ACL capability contract, path/alias/SMB and incremental-provider semantics | Claiming complete FR-01–07 acceptance or use on enterprise stores |
| Format/corpus evaluation, parser isolation, reference and sensitivity coverage | Processing untrusted/live documents or claiming sufficient privacy/reference clearance |
| Effective enterprise identity/authorization, local model tooling, egress projection/gateway/budget | Enabling relevant model/provider operations, sharing or data export |
| Immutable plans, independent execution, durable journal and verified recovery | Any source move/rename/modification/archive/delete |
| Deployment, scale, accessibility, localization and operator acceptance | Production release |

The preview must remain restricted while these gates are deferred. No existing deny rule, confirmation, partial-coverage indicator or no-write boundary is weakened. Neither clean OSV results nor installed RECORD hashes prove absence of vulnerabilities or wheel authenticity.

## Next development milestone

After the maintainer's explicit decision on the reviewed baseline, prioritize B: validated local source selection/configuration, more representative 10,000-file synthetic acceptance, scope and identity/path capability contracts, and a conservative explicit change-set design with full-scan fallback. Do not skip metadata based on directory mtime. Do not mark audit Phase 1 accepted until its exit criteria are actually met. Follow C and D afterward; optional cloud and read-only planning remain independent tracks with the existing hard gates.

If integration approval is not yet provided, retain the review candidate unmerged and keep subsequent development changes narrowly scoped. Avoid repeatedly expanding priority A to implement future-phase features or unbounded production assurance work.

## Candidate code CI evidence

Code SHA `5241f226a3107a3f090ecfcc1e65fbb2443cd62c` passed both ten-job workflows: [push 47549980065](https://github.com/DOKOS-TAYOS/docrefactor/actions/runs/47549980065) and [PR 47549984469](https://github.com/DOKOS-TAYOS/docrefactor/actions/runs/47549984469). 165 distinct tests, including six Chromium journeys. No new dependencies or schema changes. Exact-head documentation checks and maintainer review/authorization are still required; no integration decision made on the maintainer's behalf.

For current follow-on priorities and handoff, see [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md), revision 2.6, and [C1_CHECKPOINT.md](C1_CHECKPOINT.md). This candidate review retains its historical exact-SHA evidence; newer implementation and CI are recorded in DEVELOPMENT_STATUS.md. Integration still requires explicit maintainer authorization and actual current-head review.

C2a exact-head synthetic contract CI: 01f1dd18f56f34f7b59dd8f5309844cc459591f6, push 47588189527 and PR 47588192431, 36/36 jobs. C2b finite tool loop is internal and synthetic-only; exact-head CI pending. No new operational capability, phase exit, model or integration authorization.

C2b verified at 4401ec5962b3fcaff2dd64f61704ca6a76d4c52f (push 47588984855, PR 47588986620, 36/36 jobs; four matrix logs confirm 296 discovered tests and all nine C2b regressions). Synthetic comparator implementation follows; exact-head report acceptance pending. No new operational capability or phase exit.

Synthetic comparator validated at ae49df54261fb99965c4b3d3e4c0692dcd807ae9 (push 47589505017, PR 47589509212; 36/36 jobs). All four core logs report 299 discovered tests and three benchmark tests passing. Both methods agree on 3/3 exact outcomes/reasons, one abstention, zero unsafe authority reports, zero model calls. C2c prototype is fictional only; no actual authority or projection of stored evidence. Exact-head C2c CI pending.


C2c validated at 903c9c466faf67a55ed72d301b711c1950ff1e2c (push 47591392366, PR 47591397198; 36/36 jobs). All four core logs 145898357997, 145898358049, 145898357995 and 145898357956 report 306 discovered tests and seven projection regressions passing. C2 checkpoint accepted for synthetic engineering only; real inference remains unsupported. D1 read-only taxonomy assessment follows; exact-head CI pending. No phase exit or integration decision.

D1 validated at eb0d0954c5178b08e84263a69222d6ca91a8d529 (push 47592157617, PR 47592163024; 36/36 jobs). All four core logs 145900779115, 145900779274, 145900779224 and 145900779183 report 313 discovered tests and seven taxonomy regressions passing. D2 adds schema v13 and internal taxonomy revision service; exact-head CI and actual v12 migration pending. No new source or inference authority.


D2 validated at a49b1af4cecf2d4a50c582a62e204e78ace09c0b (push 47592931745, PR 47592935445; 36/36 jobs). The four core logs 145903237974, 145903237834, 145903237964, 145903237769 report 319 discovered tests and six durable taxonomy regressions passing. Historical migration jobs 145903237809 (Linux) and 145903237825 (Windows) each successfully rehearse actual v10/v11/v12 databases to v13; all prior table rows are preserved, including one extraction batch/item in v12, and active databases remain unchanged. Pre-integration review: normalize the configuration parent only after checking original path components (reject links before resolution), then compare canonical state/source paths; add regressions for parent traversal/state overlap and link traversal. The existing checkpoint scanner already budgets unsupported filename encodings before queueing, and now has a native invalid-byte filename regression. No new dependencies or schema changes. Maintainer authorized incremental merging on 2026-12-06; integrate only after current-head CI and review verification, without claiming release or phase exit.


PR #1 merged at e6fdd9907f7cd73753b2b81d6bd35f6a6a476286 after 36/36 exact-head jobs at 6e06f066b9706b4a8a3c1748341117221e6cff6d (47635386823, 47635390869), both review threads resolved. Main push 47635642741 passed all 18 jobs. 323 core tests discovered on all matrix platforms; path-overlap and link regressions passed on Linux/Windows, invalid-byte filename regression passed on Linux and was intentionally skipped on Windows. The merge preserves the development history and is not release acceptance. D3 introduces the local authenticated taxonomy API and bilingual browser panel for current revision, exact preview/approval, withdrawal and paginated history. POSTs require the existing CSRF/origin guard and a session-specific server HMAC binding the service digest; the service recomputes under its write transaction. Browser previews are invalidated on editor changes, root change, scan refresh, scope change and logout; stale responses are discarded. No schema, dependency, access policy, model or source operation changes. Exact-head CI pending.

D3 validated at f1ee3cec1d9ff5c14710b0911fc570fe290a6a42 (push 47636596126, PR 47636601378; 36/36 jobs). All four push matrix logs 146041101268, 146041101272, 146041101289 and 146041101381 report 325 discovered tests; the new taxonomy API test passes in the 28-test optional-server profile on every platform. Browser job 146041101132 executes all 11 browser tests including the new taxonomy lifecycle. PR #3 merged normally at 0280283dc23b0d6d17d628a0ec94d56577d56bf3 using the verified head, with no unresolved review findings. Post-merge main CI must be checked separately.

D4 introduces read-only naming assessment using only the latest approved, nonwithdrawn taxonomy revision for the requested source and latest finalized scan, under the same scoped database read transaction. No arbitrary patterns, path output, content reads, replacement names, placement, source writes, new grants, model or egress. Absent, withdrawn, stale, unsupported or pattern-free revisions abstain without counts. Reports bind the current revision, source index, scope and scan; optional expected scan/revision IDs reject stale selection. Explicit read/AI denials and the existing 25,000-row cap apply before aggregation. Counts cover only permitted observed regular files and may overlap; partial coverage is not compliance. CLI and authenticated GET API added; browser presentation and scoped context re-entry/reapproval remain next. Five core regression methods and one API regression added; exact-head CI pending. No schema or dependency changes.

D4 core/CLI/API validated at 74f16f546aec3349d2592797327ec42390d85513 (push 47637971394, PR 47637975788; 36/36 jobs). All four matrix logs 146045461418, 146045461428, 146045461531 and 146045461566 report 331 discovered tests, all five new core naming tests passing, and the new API test passing in each 29-test optional server profile. Post-D3 main workflows 47637647321 and 47637591590 also completed successfully.

D4b exposes the aggregate naming assessment in the existing bilingual taxonomy panel. The requested scan and saved revision ID are pinned; scope, source, scan, revision and historical status must match the loaded state before rendering. The operator assesses the saved revision, never the editable draft. Results clear on editor changes, new previews/approvals, source/scope/session changes, refresh and scan start; outdated asynchronous results are ignored. Abstention, partial coverage, omitted rows, row limit and zero assessed files have explicit states. Literal DOM text and bounded counts only; no paths, source content, filename suggestions, policy or placement authority. Adds one independent real-browser regression covering abstention, partial coverage, exact opposing-separator counts, malicious fixture non-disclosure, bilingual rendering, unsaved edits, source switches, rescan/reapproval, withdrawal and logout. No dependencies or schema changes. Exact-head browser CI pending.

D4b validated at 0d0dd59fbfa7287ae91956a9620189e678fb2b90 (push 47639778341, PR 47639782023; 36/36 jobs). Browser jobs 146051261083 and 146051272732 each ran all 12 tests including test_approved_naming_assessment_and_invalidation. PR #4 merged at c5254dc8b985cb12b86b9aca24df9b821383857d, exact head pinned and no review threads or submitted reviews at merge. Main push 47640273712 was queued at the start of D5; verify separately.

D5a adds explicit operator-supplied, fresh context re-entry preview and approval for a selected source and current scope. No historical-scope lookup, copy, predecessor linkage, inference or automatic policy. Canonical versioned digest binds source identity, root index, scope, key, category, exact statement and provenance. Preview reads only current-scope key/limit preconditions and never creates state. Approval requires exact digest and explicit confirmation; existing transactional revision writer rechecks current managed policy, empty predecessor and quota. Replays, concurrent insertion, withdrawn keys and changed inputs/scope/root reject. No schema change: approval creates a normal new local declaration; the digest is transient, not persisted as a migration receipt. Ordinary context-revise remains supported for direct declarations/corrections. Four synthetic core/CLI regressions added; exact-head CI pending. API/session-bound preview and browser workflow remain next.

D5b exposes strict bounded authenticated POST /api/context/reentry/preview and /approve, with CSRF/origin guard and separate process-random HMAC domain/key binding the digest to the session. The service revalidates the exact declaration and transactional preconditions. Browser explicitly previews the manually entered new key and displays exact declaration, provenance, scope/source and digest as literal text. Draft edits, reset, ordinary save, root/scope/session changes and scan start clear proposals; asynchronous preview responses are checked against the exact editor snapshot. Approval requires explicit confirmation, uses only the captured preview body, and reloads current scoped declarations. Two API and one browser regression added for strict input, session replay, stale scope, no old-scope disclosure, literal rendering, draft/root/session cleanup and ordinary editing separation. No schema, dependency, model or source operation changes. Exact-head acceptance pending.

D5a validated at 5eb2a6e05a4475f36c9bdbe76fb7bae5ed331941 (push 47640602911, PR 47640608656; 36/36 jobs). All four push matrix logs 146053874322, 146053874511, 146053874248 and 146053874275 report 336 discovered tests and all four new context re-entry tests passing. Both post-D4 main workflows 47640273712 and 47640401256 passed all 18 jobs each.
