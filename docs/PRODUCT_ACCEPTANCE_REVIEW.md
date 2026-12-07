# Product acceptance review: revision 2.23, local workflow and recovery

Reviewed against PRODUCT_SPECIFICATION.md at main 7fc58d4da50912db1f8a62cced6a4663f303fc4f, 2026-12-06. PR #15 accepted at c519d34e612fcae929f341ec71951f637832ec58 (ordinary push 47671185739, PR 47671191110; distribution push 47671185725, PR 47671191123; 40/40 jobs). Merged at 7fc58d4da50912db1f8a62cced6a4663f303fc4f. All four distribution jobs installed the base and optional server wheels offline, checked 13 packaged web assets and completed the 100k-file benchmark. See DISTRIBUTION_ACCEPTANCE.md for measured evidence. This accepts the restricted installed-wheel and 100k synthetic checkpoint, not a release.

Updated at main b26c1307278dc7351b0c6b760661d02ca55ba14d after PR #26. PR #26 accepted at 354ff12269d02fcfd605ab253e5924f33d4349b5 (push 47688722291, PR 47688753828; 36/36 jobs), merged at b26c1307278dc7351b0c6b760661d02ca55ba14d. Four push core jobs 146206086240, 146206086320, 146206086351 and 146206086394 discovered 411 tests; native ACL-preservation, ACL-change refusal and actual process-termination/restart tests passed on Windows/Linux with Python 3.11/3.12. This accepts the fixed fictional scenario v2/intent v3 only: byte backup, observed ACL preservation, no metadata reconstruction or actual document move authorization.

This is a requirements/evidence review of the current README, plan, acceptance and applicable contracts, not an exhaustive source/security audit. A restricted feature is not a phase exit. All original requirements and safety gates are retained.

| Requirement | Delivered evidence | Remaining functional acceptance |
|---|---|---|
| FR-01 | CLI and separate authenticated setup select explicitly authorized local roots; observed identities, overlap checks | Native picker/usability; SMB, native identities and complete alias/overlap semantics |
| FR-02 | Read-only audit, explicit bounded byte reads; synthetic rehearsal writes only its own generated replica, with native ACL observation checks | Independently operated prepared copy under enforced OS read-only access, concurrent/hostile-source assurance |
| FR-03 | Paginated inventory, path IDs, revision observations, coverage issues, native ACL/owner observation; Linux effective-ID access and Windows DACL token observations | Effective rights/share permissions, stable native identity, supported completeness in real stores |
| FR-04 | Durable scan checkpoints, comparison/materialization, explicit path hints, boundary fixtures | Trusted native change discovery, network interruption/concurrency acceptance, rename continuity |
| FR-05 | Deny-only rules, managed digest approval, exact/subtree/extension/substring/glob/bounded regex and size | Content MIME and ACL/tag/dependency predicates with complete fresh evidence; dedicated editor acceptance |
| FR-06 | Tree/search, scoped reports/issues, historical reconciliation and sibling evidence | Governed report export beyond local JSON/stdout, operator acceptance of filters and reporting |
| FR-07 | Exact same-directory bounded equality, stale/hardlink abstention | Effective rights, inbound references, keep/retire workflow, verified quarantine/recovery |
| FR-08 | Candidate families, human designation, byte/lexical comparison | Verified owner role/native history, quality acceptance and recoverable configurable archive |
| FR-09 | Bounded TXT/Markdown/OOXML and Linux PDF extraction, stored limited graph, durable batches, exact-draft historical reference impact | Broader formats, reference resolution and validated patch adapters; host isolation, complete inbound coverage |
| FR-10 | Conservative heuristic signals, S2–S4 revision-bound review; v2 TXT/Markdown additive credential detector; two real-model synthetic comparisons, candidate rejected | Broader PII/secret/locale/format coverage, NER, native labels, review cost and false negatives |
| FR-11 | Offline fictional gateway, consent, budget reservations/settlement, cache, revocation tests | Trusted workspace projection, actor/provider grants, real dispatch and actual billing acceptance; default zero |
| FR-12 | Versioned guided declarations, categories/provenance, explicit re-entry | Real conversational onboarding and independent user acceptance |
| FR-13 | Finite bilingual scoped query grammar, validated table/chart/graph/Markdown, no arbitrary execution | Actual natural language/model orchestration, secure retrieval and operator acceptance |
| FR-14 | Approved extension taxonomy, naming assessment, deterministic candidate placement; explicit per-candidate filename edits accepted | Rich naming/placement rules, calibrated local model suggestions and meaningful minimal-move optimization |
| FR-15 | Immutable blocked drafts, exclusions, per-file name edits, paired paginated historical tree/search, bilingual navigation | General editing and executable operation status tied to immutable plan and approvals |
| FR-16 | Historical digest-bound draft, explicit live metadata and limited native access observations; historical reference-relation impact | Complete live dry-run of permissions, dependencies, storage, collisions, recovery and independent execution approval |
| FR-17 | Fixed fictional move/rollback with actual process interruption, restart and native ACL preservation/refusal tests; backup is bytes only | General independent narrow executor, rights, metadata preservation, durable directory operations, verified backup and rollback on authorized copy; no permanent deletion |
| FR-18 | Bounded offline Graph/Drive metadata protocol adapters | OAuth, real read inventory, effective ACL/history/change tokens, separate principals, conditional writes and live tenant evidence |
| FR-19 | Real historical inventory collection assessment, purpose separation, all items blocked | Positive native rights/purpose grant, complete evidence, actual virtual membership/retrieval, revalidation/revocation, separately approved export |
| FR-20 | Python 3.11/3.12 CI, installed wheel and server extra offline, model-free CLI/web | Supported native installer/container profile, trusted local runtime CPU/GPU, deployment isolation and usability |
| FR-21 | Sanitized events, resumable jobs, bounded diagnostics, retention assessment, 10k/100k measurements and fictional budget ledger | Real cost ledger, complete progress/retention authority, safe activation/deletion, 1M scale and operator acceptance |
| FR-22 | MIT, exact dependency pins/notice/RECORD checks, point-in-time OSV, bilingual UI and synthetic CI | Complete artifact provenance/SBOM/license/security review, accessibility and independent bilingual guide/operator acceptance |

## Decision and next work

Revision 2.23 changes delivery order, not the original FR-01–22 or their safety gates. The restricted local workflow, real-model negative experiments, native access observations, historical reference impact and fixed synthetic recovery now supply enough engineering evidence to stop accumulating stand-alone demonstrations. The current critical path is an independently operated local audit/planning preview, then a purpose-bound recovery and execution acceptance contract. The first Qwen candidate is not adopted; keep the measured lexical improvement. Do not equate any current process ACL observation or historical dependency result with effective operation authorization. Keep model-free operation, no source writes and no real provider/egress by default.

The active L1 acceptance and L2/L3 dependency gates are defined in DEVELOPMENT_PLAN.md revision 2.23. Independent operator feedback is now the next critical evidence, not another synthetic-only feature. L4 intelligence, L5 enterprise and G industrialization remain open. No original phase exit, release or authority is granted.

The current single-operator loopback preview is useful for audit and preparation of blocked historical drafts on fictional or explicitly prepared trusted static read-only copies. It is not yet a document reorganization executor, local LLM application, enterprise connector service or AI corpus exporter. No release, live provider, paid inference, source mutation, recovered-state activation, retention deletion or export authorization follows from this review.

For operator steps see OPERATOR_GUIDE_ES.md and README.md. For precise gates use NATIVE_PATH_AND_ACL_CAPABILITIES.md, POLICY_EVIDENCE_CONTRACT.md, C1_CHECKPOINT.md, LOCAL_INFERENCE_CONTRACT.md, PLACEMENT_CONTRACT.md, FUTURE_SECURITY_CONTRACTS.md, ENTERPRISE_CONNECTOR_CONTRACT.md, COLLECTION_CONTRACT.md, STATE_RECOVERY_AND_RETENTION.md and DISTRIBUTION_ACCEPTANCE.md. For the next implementation read exact source/tests for the selected defect or feature; the ledger is not a substitute.

2026-12-06: PR #19 accepted (see DEVELOPMENT_STATUS.md). A separate C2d CPU experiment is now explicitly authorized, not real-workspace inference or adoption. See LOCAL_MODEL_EVALUATION.md for the limited experiment and pending evidence.

C2d update: both authorized isolated experiments completed; the evaluated model configuration was rejected, the bounded additive lexical rule was adopted in PR #22. See LOCAL_MODEL_EVALUATION.md and DEVELOPMENT_STATUS.md. Further model selection needs an independent holdout and separately authorized artifacts.

## L1 operator feedback and visual redesign

Independent L1 partial operator report, Windows 11 Home build 26300, Python 3.12.10, DocRefactor 0.1.0a1 at 6b6cebc353519ef40bbce1ccc71969feb8d6ea32: clean server-extra install (7.01s), check (0.17s), scan (0.25s), report (0.15s) passed; local login page loaded; 5 files/6 directories and zero before/after differences. Operator did not complete manual journey and explicitly rejected current UI intuitiveness, requesting the Marketing Web Analytics interface and visual sitemap as reference. Windows console executable/background launch issues reported without exact error; python -m docrefactor and interactive server worked. Do not mark L1 passed or invent reproducible CLI defects.

Reference: DOKOS-TAYOS/Marketing_web_analytics main c1d8575affcd7f2816afcca8ccb5fd7850c4a865, docs/portable-viewer.md, docs/viewer.md, web/hierarchy.js and web/portable.css. Reproduce the interaction/design patterns independently (distribution licensing of reference unresolved; no direct code/assets copied). First vertical increment: actual focused views with persistent workspace navigation/source selection, visual hierarchy as default Explore mode, colored branch cards on dark canvas, lazy expansion with 10-child pages and 180 visible cards maximum, selected-file contextual inspector reusing existing authenticated controls, compact diagnostics, selectable list mode and explicit comprehensive All sections fallback. Search results are flat, never inferred links. Clear map and selection on inventory/root/session/policy changes, ignore stale responses; no new API, content access, dependencies, storage or write authority. English/Spanish labels, keyboard controls, responsive layout and browser regression; exact-head CI pending. Further visual fidelity and UX acceptance require operator comparison, not code-only inspection.

## Paired visual plan comparison

Adapt the paired saved-draft tree comparison to the visual workspace: two bounded, paginated card views of the same historical directory or flat search, distinct file/folder appearance, explicit moved/conflict labels, shared item-ID selection and contextual current/proposed path inspector. Navigate directly to either recorded parent and keep selection across pages, indicating when the counterpart is not displayed. List fallback, localized labels, keyboard selection, responsive layout, no new API or dependency. This is a synchronized level-by-level comparison, not a simultaneous whole-inventory graph, drag-and-drop editor or live filesystem view. Invalidation clears selection on edits, scope changes and logout. Existing exact digest and approval controls remain unchanged; all operations are blocked. Extended real-browser saved-plan journey verifies both endpoints of a renamed move, mode and language changes, parent navigation and cleanup. Exact-head CI pending.

## Focused visual audit

Focused audit workspace exposes the existing scoped diagnostics directly, without duplicating controllers or changing endpoints. Keep entire-inventory metrics separate from explicitly loaded selected-source/folder historical totals. Show recorded coverage issue counts as selectable category bars linked to the existing paginated issue listing; retain the raw category filter and redaction, no severity or completeness inference. The same diagnostics DOM returns to Explore or All sections when changing views. Locale, source switch and logout regression; no source-content reads, new persistence, data export or authority. Exact-head CI and actual visual evaluation pending.

## Visual reference neighborhood

Add a direct historical reference neighborhood to Explore, inspired by Marketing Web Analytics' link map but distinct from directory containment. Incoming/outgoing selection and existing pagination (50 observations per page), group resolved edges by authorized endpoint item ID, show directed arrows, select a neighbor to inspect recorded lines/status/fragment limitations; unresolved statuses are counted separately without fabricated nodes. Existing table fallback retained. Optional include_paths flag on existing authenticated dependency API labels only endpoints already admitted by same-scope _entry read checks in the same transaction, bounded to 1024 UTF-8 bytes per path (null if unavailable/overlong). Default ID-only response unchanged, no raw reference text, no content reads, new storage or permissions. Graph is a one-hop page, not a complete graph or proof of absent dependencies. Scope/session/direction/page cleanup, English/Spanish, actual saved fictional reference regression, no dependency additions. Exact-head CI pending.

PR #31 initial head 57c31899def3ccfaa50247419e9ad1171ac2fb09 failed four core jobs and the browser job in each CI run (47802563148, 47802602088): the optional path-label parameter and its validation were inadvertently attached to review_history rather than dependencies. Corrected the signature and preserved strict boolean validation, default ID-only responses and existing endpoint read checks. Added an invalid-flag regression. Corrected-head CI and independent visual/operator acceptance remain pending; no local execution claimed.

PR #31 accepted at 2e59ad8e2eab39dade94770bb65a43e39f604074 (push 47805200224, PR 47805208010; 36/36 jobs), merged at dfa5d9b47d0420ae344ac74cb46b7c747f95bf3b. Both Chromium jobs 146581208165 and 146581235733 passed 21 tests, including the observed-edge graph journey.

## Local conversational workspace

Create a focused model-free conversational workspace inspired by the Marketing Web Analytics chatbot, independently implemented: suggested questions, bottom composer and presentation picker, selected question/structured response and a five-turn in-memory history rail with explicit reset. Selecting a previous successful response is local display only, not a request, inference or contextual follow-up. Every query is independent; no history is transmitted or persisted. Clear turns and results on source, scan, session, policy and organization context changes; keep stale-response guards and existing result rendering. Bilingual responsive UI, no dependencies or API changes. Exact-head browser/CI and independent rendered/operator acceptance pending.

PR #32 accepted at cf414afcb2dd5891c73cec1a53c9037cbc04a485 (push 47807890693, PR 47807902656; 36/36 jobs), merged at 716a22226a5b82fc3d7b5dade5e984d45f398800. Both Chromium jobs 146590450657 and 146590490430 passed all 21 tests, including structured query history and cleanup.

## L1 visual acceptance preparation

L1 visual acceptance preparation: the reference documentation describes dedicated views, a central bounded hierarchy, contextual inspection and independent link-map semantics, as well as a scoped chat layout. DocRefactor now has corresponding restricted views; the reference also supports resizable panels, pan/zoom and broader graph layouts, which are not claimed here. Add opt-in local PNG captures of five authenticated synthetic journeys at 1440×900 and 390×800, using the existing browser tests, no automatic CI artifacts, no real data, no additional dependencies. Add a narrow conversational layout check. The captures are evidence for manual comparison, not screenshot-diff or accessibility acceptance. Rendered comparison was not performed in the current environment; local checkout access failed. The remaining L1 gate is independent operator evaluation and comparison at the same viewport and locale. Do not start L2/L3 or claim L1 acceptance on automated checks alone.

PR #34 accepted at 58e4078bf033968ead74736ac4ac4a8e8a8d4695 (push 47812117176, PR 47812130584; 36/36 jobs), merged at fa1234b26295ed41bad9cbca770b80755b9e414c. Both Chromium jobs 146604918202 and 146604964016 passed 21 tests, including the narrow conversational layout. Opt-in screenshot collection itself was not executed.

## Adjustable Explorer layout

Improve the focused Explorer layout using a native keyboard-accessible inspector width control with five bounded desktop proportions, and an expanded map option that still keeps the inspector visible below the map. Layout preferences are volatile, retained across workspace navigation, reset at logout, and never sent to the server. Narrow screens and All sections keep the stacked layout; no hidden evidence or changed selection. Width changes use CSS data attributes, without inline styles, new assets or dependencies. Extend the existing synthetic browser journey with keyboard, locale, viewport, selection and logout checks. Exact-head CI pending. Actual rendered comparison and independent L1 acceptance remain open.

PR #35 accepted at 87f02a045d8c9520b70f92118077d9d0cab95964 (push 47813508599, PR 47813518591; 36/36 jobs), merged at 783cc699feff58d19d10b5f300c20beef27b1c2f. Both Chromium jobs 146609672839 and 146609707685 passed all 21 tests, including adjustable layout.

## Explorer spatial navigation

Improve Explorer spatial navigation with bounded 50–150% zoom in 5-point increments, native slider, zoom buttons and Ctrl+wheel inside the map; preserve approximate scroll-relative focal position. Mouse drag on non-interactive canvas background pans without changing cards, keyboard or native touch scrolling. Reset restores 100% and the initial scroll position; logout resets zoom and scope/map rebuilds reset scroll. Static CSS zoom values avoid inline styling and preserve the existing 180-card cap, lazy pages, selection and containment semantics. Extend synthetic browser journeys with slider, wheel, drag, reset, scope and mobile checks. No new API, dependencies, storage or permissions. Exact-head CI, actual visual comparison and independent L1 acceptance remain pending.

PR #36 accepted at e2caa6c2fd9ebf743516e52baa0b2183e08f4e90 (push 47814869620, PR 47814877947; 36/36 jobs), merged at 2621f9586f5043c34c2c3b5098d5f70695804d5a. Both Chromium jobs 146614337269 and 146614363664 passed all 21 tests, including zoom, panning and the bounded map journey.

## Shared light and dark palette

Unify the application and separate setup page around semantic surface, text, control, focus, selection and warning tokens. Add a bilingual native light/dark selector in the header, default light, page-local only (no storage, cookies, requests or system preference detection). Keep the existing dark graph canvases and branch colors in both themes; explicitly preserve selected map-card contrast rather than allowing generic selected-button backgrounds to override it. Preserve all controls, data, scope and authorization semantics. Extend existing synthetic browser journeys with computed palette/selection checks, live language changes, retained query result, setup and reload reset. No new assets, dependencies, API changes or automatic artifacts. Exact-head CI, actual rendered comparison, complete accessibility assessment and independent L1 acceptance remain pending.

PR #37 accepted at 4f2b1dccf6719b63c4857952486deee0cbac22fe (push 47815986330, PR 47815996465; 36/36 jobs), merged at 6011c3970b259a9c0bccd67cd440d2af9ace9a8b. Both Chromium jobs 146618164239 and 146618201951 passed all 21 tests, including the theme checks in Explorer, local queries and separate setup.

## L1 consolidation and next gate (revision 2.25)

L1 engineering remediation is consolidated through PR #37; L1 operator acceptance remains OPEN. Compare the actual rendered interfaces and execute the renewed independent synthetic journey in OPERATOR_GUIDE_ES.md before additional speculative UI features. If the operator reports a reproducible defect, prioritize its correction. While waiting for independent evidence, only design L2 admission/restoration tests; see L2_RECOVERY_ACCEPTANCE_DESIGN.md. No source-file backup, retention, restoration, executor, actual model or provider capability is authorized by this design. L2/L3 implementation gates are unchanged.


## Current L1/L2 checkpoint (revision 2.26, 2026-12-07)

PR #38 merged at `21196cd879e9898b49700bf57885cca46a31c67f`; its exact-head CI passed 18/18 jobs at `9bd6eb3bb38f2093d48709181eddc2b7335a607c` (run 47820124601). PR #33 merged at `14b66e6136eea2f68c0941bd55a041776e7ff03f`; exact-head CI, distribution and synthetic research passed 12/12, 2/2 and 6/6 jobs respectively, and the same three workflows passed on the main push. These checks validate engineering and workflow changes; they do not constitute independent L1 acceptance.

L1 operator acceptance remains OPEN pending the local rendered comparison and renewed synthetic journey in OPERATOR_GUIDE_ES.md. L2_RECOVERY_ACCEPTANCE_DESIGN.md remains a proposed test design only. Do not implement source-content backup or restoration until the L1 report is received and the recovery purpose, persistence, retention, destination isolation, rights and platform metadata profile are explicitly agreed. L3 execution remains separately gated.

## Partial operator feedback and revised delivery (2.27)

Operator feedback is partial, not acceptance. U1 addresses visible friction without changing APIs, storage or permission boundaries. Independent L1 acceptance remains open, but is no longer a blocker for read-only/pure engineering increments. See revision 2.27 for the new sequence. No recovery/write capability is introduced.

## L2a pure recovery prerequisite assessment

L2a internal pure assessment implemented in src/docrefactor/recovery_admission.py: 19 explicit hypothetical requirements and 12 reviewed/current binding fields, unknown/denied/unsupported/contradictory/malformed/stale states fail closed, stable sanitized blockers, executable always false. Six synthetic test methods enumerate missing and nonconfirmed evidence, binding changes and omissions, malformed values, extra fields, no disclosure and deterministic results. This is a prerequisite logic component, not evidence acquisition, positive native authorization, backup, recovery, executor or a public API. The actual generated-only profile, persistence/retention/isolation and native acceptance remain gated. Exact-head CI pending; no full local repository execution claimed.

PR #40 accepted at 8c3bd5cba434668c8b6d0f8d39f63eae654ba033 (CI 47826467258, 12/12; synthetic research 47826467140, 6/6), merged at 574084d553b6c023e13a37dafece814f4848f5e6. Browser job 146653978506 passed 21 tests; Linux 146653978700 and Windows 146653978927 logs confirm all six recovery admission tests passed. No independent full L1 acceptance or actual recovery.

## Historical outgoing reference coverage in preflight

L3a: expose the latest saved outgoing reference coverage category in the existing blocked preflight, distinguishing no observation, unsupported reference coverage, truncated limited Markdown, nontruncated limited Markdown and invalid stored coverage metadata. Keep historical edge counts, latest-only semantics, policy filtering and existing SQL/time/payload bounds. Invalid coverage evidence suppresses the item counts. Add localized explanation to the preflight table and explicit blocker codes for missing, unsupported or truncated reference evidence. Complete dependencies, live identities and every operation remain unverified/blocked. Tests extend the actual saved synthetic Markdown journey and cover saved non-Markdown observations and malformed coverage metadata. No schema, new API route, dependency, source-content read or write. Exact-head CI pending.

PR #41 accepted at 38f0f88f4c5d10737b7cefb38e91d75abb9e4cc1 (CI 47828137196, 12/12; synthetic research 47828137175, 6/6), merged at 2bea118b1667a5dacba791bf7564c1ee1454e93f. Main-push runs 47834656385 and 47834656335 succeeded. Chromium job 146659677070 passed 21 tests; Linux job 146659677049 confirmed both new coverage regressions.

## Bounded live portable target-name observation

L3a: additionally observe portable target-name collisions in the destination directory after the scan. Use the existing NFC/casefold key, exact historical ancestor verification before and after bounded names-only enumeration, repeated parent fingerprint and exact-path absence check. Limit 1024 entries per candidate and five seconds cooperatively across all candidates, no hard I/O timeout. If any applicable scan/read/AI restriction exists, abstain from the new enumeration rather than inspect potentially hidden sibling names. Never return names, counts or contents of other entries. Distinguish exact occupancy, equivalent spelling, bounded absence observation, restrictions, limits and changed/unavailable parents. Skip native access observations unless exact and portable target absence were both observed. No saved draft digest change, source write, schema, new route or dependency. All operations remain blocked, no native alias/race-free or execution guarantee. Synthetic tests cover new case-equivalent names, bound, restrictions, changed parent and existing source/target checks. Exact-head CI pending.

PR #42 accepted at eeda95a99cc03c6e8064a9ce4d4bdd051b178264 (CI 47836161997, 12/12; synthetic research 47836162156, 6/6), merged at 5f8c576ff051512c061db4a2b97d5fbf86306f49. Browser 146687532594 passed 21 tests; Linux 146687533146 and Windows 146687533152 logs confirm all three portable target observation regressions.

## Historical move constraint graph

L3a: compute a historical exact-path occupancy graph of selected already-visible candidates within the existing blocked preflight, using portable equivalence only to detect conflicts. Deterministic Kahn layering for the structurally conflict-free acyclic graph; duplicate sources/targets, case-only/equivalent spelling, external occupied targets, retained historical collision/denial/link blockers and cycles suppress all layers. Exact selected source occupancy adds a prerequisite, never removes its existing blocker. Cycles count participating nodes; no temporary paths or automatic cycle resolution. Report aggregate counts and hypothetical layers of existing item IDs; UI displays a localized summary and per-operation hypothetical layer where available. No filesystem access by the graph, no reference dependencies inferred, no draft digest change, execution schedule, parallel execution, approval or new route/dependency. All operations remain blocked. Six pure synthetic graph tests and two existing saved-draft regressions plus browser summary. Exact-head CI pending.

PR #43 accepted at d30ff33038c38fad246c3ba8bbce9fc164174533 (CI 47837274509, 12/12; synthetic research 47837274558, 6/6), merged at cbc40ec90a2829f3e0a7b797025b6845951c8e7a.

## L4a product-task baseline

L4a first product-task increment: add exact bilingual conversational aliases for existing inventory tasks and a closed exact file-extension query (including no extension). Preserve existing commands and literal search semantics. Filter only permitted historical file metadata, reuse bounds and scope/revision/read/AI-deny gates; distinguish matched count from returned rows. Structured table and raw UI support, localized examples and browser regression. No model, source-byte reads, new persistence, dependencies or authority. Author-written synthetic regressions are not independent holdout results. See L4_TASK_EVALUATION.md for preregistered evaluation design. Exact-head CI pending.

## L4a approved taxonomy drill-down

L4a category drill-down: query permitted historical files by the exact category of the current operator-approved extension taxonomy, including unclassified files. Read taxonomy and inventory in one policy-checked read snapshot, reject missing, withdrawn, stale, unsupported or unknown category requests, and identify the historical taxonomy revision in both raw and structured results. No inferred classification, changed approval digest, source content read, persistence, execution or new dependencies. Bounded results, matched counts, bilingual UI and synthetic regression coverage. Independent task holdout remains pending.

PR #44 accepted at c92469caedda706b70f99296ffda62b631072094 (CI 47838893008, 12/12; synthetic research 47838893098, 6/6), merged at aebc641e8d890112adbdd210143d981a6bbc07b6. Chromium job 146696996963 passed 21 tests; Linux job 146696997114 and Windows job 146696997131 discovered 433 core tests and passed both new bilingual/extension regressions. Independent L4 holdout remains pending.

Category drill-down exact-head CI pending. Historical category answers retain their original revision label in the in-memory conversation, not a live taxonomy claim; a subsequent request reads the current approved revision. No independent product acceptance claimed.
