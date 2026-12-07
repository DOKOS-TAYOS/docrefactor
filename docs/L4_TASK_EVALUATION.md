# L4 product-task evaluation design

Status: author-prepared protocol, independent annotation and evaluation pending. The prior Qwen 0.5B synthetic credential experiment was not adopted. Do not tune against its observed fixtures or claim a new independently evaluated model.

## Tasks and evidence

Use separately generated fictional inventories, organization declarations and bounded extraction observations. Freeze fixture manifest, exact expected observations and permitted scope before evaluating candidates. Keep separate development, validation and independent holdout sets grouped by invented organization and document family; do not split near-duplicate variants across partitions. Holdout labels must be prepared or reviewed independently of implementation, before exposure to candidate predictions. No actual user files, secrets, provider, model artifact download or network dispatch authorized here.

| Task | Deterministic baseline | Independently specified ground truth |
|---|---|---|
| Inventory questions (English/Spanish) | Closed analytics grammar and scoped metadata query | Intent, normalized parameter, exact historical rows/count, correct abstention |
| File taxonomy and placement | Explicit extension rules, naming assessment, blocked candidate paths | Independently approved category, ambiguity, justified destination, constraints |
| Document evidence | Existing bounded extraction adapters | Supported field/reference observations, unsupported/partial coverage and false positives |
| Version family and organization | Existing lexical groups and operator declarations | Families, distinct revisions, uncertainty, no inferred current/owner |
| Reorganization suggestion | Existing historical draft and preflight | Selected candidate and review blocker accuracy, minimal useful moves, no execution authority |

Include unsupported requests, ambiguous terms, mixed languages, injected commands, stale scope, denied files, misleading suffixes, overlapping categories and incomplete evidence. Never score a withheld item as a known negative or treat absence as clearance. Use exact result equivalence for deterministic queries; for suggestions record precision/recall, coverage, abstention and independently assessed usefulness. Report per-task, language and permission/coverage partitions; no aggregate masking of unsafe behavior. Any restricted disclosure or false execution/egress authorization fails the candidate regardless of average accuracy.

## Evaluation sequence

1. Freeze independent fixture definitions and expected outputs with source manifest hashes. Keep independent holdout separate from code/tuning fixtures.
2. Run current deterministic product tasks; record completed, partial, unsupported, invalid, error and abstained cases separately. Compare against exact truth; record runtime, peak memory where available, review time and operator correction effort.
3. Improve deterministic baseline only on the development/validation partition. Record chosen rules and rationale before unsealing holdout.
4. Only if separately authorized, evaluate a specific pinned local model/runtime against the frozen baseline and same admissible representation, with resource/quality gates agreed before execution. No new egress, general tool execution, persistent source representation or actual workspace inference.
5. Adopt only if independent results justify meaningful improvement and all safety gates pass. Otherwise retain baseline and document limitations.

The first increment adds closed bilingual aliases and exact extension filtering to the product. Its synthetic regression fixtures are visible to implementers and cannot be considered an independent holdout. This protocol is not an implemented benchmark or authorization to obtain any model.

## L4a approved taxonomy drill-down

L4a category drill-down: query permitted historical files by the exact category of the current operator-approved extension taxonomy, including unclassified files. Read taxonomy and inventory in one policy-checked read snapshot, reject missing, withdrawn, stale, unsupported or unknown category requests, and identify the historical taxonomy revision in both raw and structured results. No inferred classification, changed approval digest, source content read, persistence, execution or new dependencies. Bounded results, matched counts, bilingual UI and synthetic regression coverage. Independent task holdout remains pending.

PR #44 accepted at c92469caedda706b70f99296ffda62b631072094 (CI 47838893008, 12/12; synthetic research 47838893098, 6/6), merged at aebc641e8d890112adbdd210143d981a6bbc07b6. Chromium job 146696996963 passed 21 tests; Linux job 146696997114 and Windows job 146696997131 discovered 433 core tests and passed both new bilingual/extension regressions. Independent L4 holdout remains pending.

Category drill-down exact-head CI pending. Historical category answers retain their original revision label in the in-memory conversation, not a live taxonomy claim; a subsequent request reads the current approved revision. No independent product acceptance claimed.

## L4a classification suggestion baseline

L4a classification suggestions v1: explicitly request a bounded review of unclassified files using the current approved extension taxonomy. Only permitted observed file metadata in the exact parent folder contributes; require at least two distinct lexical filename-family stems with one unanimous approved category. Conflicting categories, weak evidence and partial inventory/denials/row truncation abstain. Lexical stems are not verified independent documents; co-location is a weak heuristic, not semantic classification or confidence. Output up to 20 unclassified files with category-or-null, reason and supporting family count; overall matched count covers only examined permitted metadata. No changes to rules, approvals, saved drafts or source, no raw content, model, persistence, route, workflow or dependency. Raw/table UI identifies the historical taxonomy revision and explicitly marks suggestions as non-approved. Synthetic tests include positive, ambiguous, insufficient, partial and stale cases; independent quality evaluation remains pending.

PR #45 accepted at 897d91e053ecfce01de38cb3a8fca6abe19c8940 (CI 47839923133, 12/12; synthetic research 47839923128, 6/6), merged at 261c819fefbd95725a8533bab08b1b67b65314c8. Linux job 146700565592 and Windows job 146700565596 discovered 435 core tests and passed both category regressions. Browser job 146700565613 ran 21 tests successfully. Classification suggestions are a new unvalidated heuristic, not independent L4 acceptance.

Classification suggestion exact-head CI pending. Evaluate precision and abstention on independently specified fictional folder structures, including heterogeneous folders, repeated document families, misleading extensions and intentionally misplaced documents. Do not equate heuristic agreement with semantic correctness or derive automatic extension mappings from suggested categories.

## L4a historical reference suggestion comparator

L4a reference-based classification suggestions: separate opt-in bilingual query comparing the existing folder baseline with a new historical outgoing-reference heuristic. Use latest stored Markdown v2 observation in the same scope/scan/source, bounded to 64 KiB of JSON and 128 references per returned item, verify digest and observation binding; only permitted classified file targets in the already filtered inventory participate. Require at least two distinct lexical target families with unanimous category; insufficient distinct families, mixed categories, unresolved/fragment/self/unclassified targets, malformed/truncated/unsupported observations, incomplete inventory and contradictory observed folder categories abstain. No raw target text, names of supporting targets, content reads, persisted changes, inferred approval or execution. Return same table shape with separate method identifier and localized reasons. This is relationship evidence, not semantic classification or calibrated confidence. Independent quality evaluation still pending; exact-head CI pending.

PR #46 accepted at 4364211c2238ee09e7c613a79d2b847c8fae73ce (CI 47840821875, 12/12; synthetic research 47840822040, 6/6), merged at f94510cc6d978d0682a4d49cf23791b4062b0db5. Linux job 146703695039 and Windows job 146703694916 discovered 437 core tests and passed both classification regressions. Browser job 146703695451 passed 21 tests. Independent classification quality remains unverified.

Compare folder and reference heuristics on the same frozen fictional cases, including counterexamples to co-location and reference-category agreement. Repeated links do not increase lexical support. The reference method checks historical derived payload consistency, not live authenticity, source changes, complete link coverage or independent semantic labels. Both comparators remain unapproved. Exact-head CI pending.

PR #47 accepted at 5e8bd4dc6e962c86199d4ce3c3100669e5416a36 (CI 47841801685, 12/12; synthetic research 47841801810, 6/6), merged at 8a3c3047a4e3c8ca4e6f2806cddc6cf2aac7560b. Linux 146707118746 and Windows 146707119248 discovered 439 core tests and passed both reference regressions; browser 146707118771 passed 21 tests.

## L4a classification development benchmark

L4a fixed author-labeled development challenge corpus (not independent holdout): ten fictional organizations/cases, nine known intended categories and one unknown, evaluated through actual inventory, taxonomy approval, explicit synthetic evidence recording and both product suggestion queries in isolated temporary workspaces. Includes true agreement, remote references, misleading agreement, mixed folders/references, repeated links, missing observation, unresolved reference, AI denial and unknown ground truth. Reports correct/incorrect/abstained, precision conditional on suggestions, coverage and correctness over all known labels, locale partitions and fixture manifest digest. Verifies source fixture byte digests/directory sets and no inference/execution/egress authority. Run `python -m docrefactor.classification_benchmark` with no arguments in an installed environment. Only generated synthetic data, no user paths or dependencies, no new workflow. Tests deliberately preserve a counterexample where both methods are wrong; fixed expected counts are regression expectations, not measured holdout quality. Exact-head CI pending; do not tune against this set or claim semantic acceptance.

PR #48 accepted at 50b920161948be7aee35f327589746bb6309cbbc (CI 47848408243, 12/12; synthetic research 47848408269, 6/6), merged at 968cda25665a2bec717144523c42676bbb1d3d0c. Linux 146730310572 and Windows 146730310865 discovered 441 tests and passed the two benchmark regressions; browser 146730311529 passed 21 tests. On nine author-labeled known cases, the verified assertions imply folder 4 correct / 1 wrong / 4 abstained (precision 80%, coverage 55.6%); reference 2 correct / 1 wrong / 6 abstained (precision 66.7%, coverage 33.3%). One unknown truth excluded. This is development evidence, not independent holdout quality. Do not tune against these cases.

## Local startup ergonomics

G startup ergonomics: opt-in --generate-token on serve and serve-setup creates a fresh 256-bit random hexadecimal credential only when stdin and stderr are terminals and the corresponding environment variable is absent (including empty values). Display credential once on terminal stderr after app construction succeeds; no file, environment, URL, stdout or browser launch. Terminal recording/scrollback remains a disclosure risk; use a private unrecorded terminal, do not share or reuse the token. Preserve existing hidden prompt and environment behavior by default, distinct setup/audit credential roles, existing validation, localhost, session/CSRF/guards. No model, source operation, dependency or workflow. Six focused regression methods, exact-head CI pending. Distribution-scale evidence is unchanged; no release or independent L1 acceptance.

PR #49 accepted at 9a1397fe29cf7e0cb64314b0d01e5bb35e3957ef (CI 47851123734, 12/12; synthetic research 47851123599, 6/6), merged at 41b44bf941e2aaed0ae940f43070f2a76a5bf92c. Linux 146739779666 and Windows 146739780400 discovered 447 core tests; four dependency-free startup tests passed, two optional startup tests were skipped before server installation and were not selected in the subsequent optional suite. Browser 146739779483 passed 21 tests. Add the existing startup suite to the server-extra step to close this specific coverage gap; no new workflow or job.

## Semantic classification evaluation preparation

L4 semantic evaluation preparation: fixed sixteen-case bilingual fictional annotation packet without labels, frozen manifest hash, exact label/result coverage and candidate-status validation, reject simulated restricted dispatch, actual folder/reference product baseline comparison, paired gains/losses and aggregate/eligible/language metrics. No actual model predictions, independent holdout claim, new runtime or external data. Four synthetic evaluator regressions use artificial results only to verify scoring; no quality claims. See SEMANTIC_CLASSIFICATION_EVALUATION.md for independent annotation, candidate class, representation, resource/quality and artifact decision procedure. The prior authorization does not cover this new task or different model. Maintain actual inference and recovery gates. Exact-head CI pending.
