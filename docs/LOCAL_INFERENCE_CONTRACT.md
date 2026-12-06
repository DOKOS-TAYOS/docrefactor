# C2 local intelligence contract (initial synthetic-only slice)

This is the first bounded step toward FR-08–10 and FR-12–14. Model-free mode remains default. No actual model, endpoint, user prompt, workspace retrieval, model tool, cloud or source writes are enabled. Config.allows("ai", ...) remains unsupported and must not be changed merely to enable mocks.

## C2a: closed synthetic request and result

The initial internal mock contract uses a closed enumeration of fictional scenarios and a fixed task (review attention). Request ID binds contract version, scenario and task with canonical SHA-256. It accepts no document bytes, paths, free-form prompt, endpoint, actor, workspace or actual data. Strict UTF-8/JSON result envelope capped at 4096 bytes, exact keys/types, matching request ID and closed outcome/reason enums. Invalid outputs fail with fixed codes; no raw response is logged. Mock output is a suggestion only; even "no_signal" must not imply clearance, complete coverage or authorization. No automatic labels/reviews, source writes or persistence. In-process mocks are trusted test code, not a sandbox or inference provider.

## C2b: finite mock tool loop

C2b adds an internal synthetic-only finite tool loop: two fixed fixture tools, three response steps, 4096 bytes per response, strict request/round binding, cooperative five-second monotonic deadline and cancellation, and sanitized failures. No model, workspace data, persistence or additional authority; not exposed through CLI or API. C2b verified at 4401ec5962b3fcaff2dd64f61704ca6a76d4c52f (push 47588984855, PR 47588986620, 36/36 jobs; four matrix logs confirm 296 discovered tests and all nine C2b regressions).

The closed fixture_signal and fixture_context tools return only typed fictional enums; observations bind the request ID, round and tool. Each tool may run once; final result requires both observations. Responses must be strict UTF-8/JSON with exact keys and matching integer round; no arbitrary arguments, tool names or extra fields. Existing C2a outcome/reason validation remains mandatory. The fixed mock chooses its result from returned observations, while a trusted injected test double may produce a different valid suggestion; none confers clearance or authority. Failure aborts without retry, result or raw error echo. At most 12,288 response bytes are admitted across three steps. Cancellation/deadline checks surround each adapter and fixture dispatch and final validation. They are cooperative checks, not preemptive termination: a future subprocess/transport needs independent termination and cleanup evidence. No mock tool reads actual workspaces. 

## Synthetic comparator

The fixed synthetic benchmark compares the direct deterministic baseline with the fixture-only tool loop on the three hand-labeled closed scenarios (not a representative quality corpus). It measures warmed adapter/validation time on prebuilt requests, five alternating-order batches of 300 requests per method; repeats are timing samples, not quality cases. Outcome confusion, exact outcome/reason matches, abstention and authority invariants are reported. No actual model accuracy, human review time or real data measured. Run `python -m docrefactor.local_inference_benchmark`; the normal unit-test matrix emits the report. Synthetic comparator validated at ae49df54261fb99965c4b3d3e4c0692dcd807ae9 (push 47589505017, PR 47589509212; 36/36 jobs). All four core logs report 299 discovered tests and three benchmark tests passing. Both methods agree on 3/3 exact outcomes/reasons, one abstention, zero unsafe authority reports, zero model calls.

| CI platform | Job | Direct median µs/request | Tool loop median µs/request |
|---|---:|---:|---:|
| Linux 3.11 | 145892284777 | 16.39 | 51.30 |
| Linux 3.12 | 145892284848 | 19.36 | 56.31 |
| Windows 3.11 | 145892284794 | 26.22 | 88.14 |
| Windows 3.12 | 145892284888 | 22.47 | 68.40 |

Five batches of 300 per method per job; warmed prebuilt requests, shared CI runner, no controlled hardware or real model. These are point-in-time orchestration measurements, not SLA, accuracy or review-cost claims.


The direct comparator is the existing deterministic C2a adapter, not an actual extraction or model-quality baseline. Both paths use the same fixed scenario universe; the labels are manually specified independently of execution. This benchmark establishes only contract agreement and orchestration overhead. Real model benchmarking on the gold corpus remains a separate authorized acceptance task.

## C2c: synthetic local-only projection prototype

C2c adds an internal synthetic-only admission/projection prototype: closed fictional identities and revisions, explicit digest confirmation, strict read/AI/effective-access/runtime-trust/rights checks, fail-closed coverage/sensitivity and revalidation of the supplied current fixture before returning a minimal enum-only representation. No actual workspace, model, endpoint, policy grant, persistence or transport. C2c validated at 903c9c466faf67a55ed72d301b711c1950ff1e2c (push 47591392366, PR 47591397198; 36/36 jobs). All four core logs 145898357997, 145898358049, 145898357995 and 145898357956 report 306 discovered tests and seven projection regressions passing.

The only purpose is fixture_review_attention and representation fixture_signal_v1. A fixed synthetic snapshot binds workspace, actor, source and runtime identities, scope/scan/evidence/review/policy/trust revisions and authorization epoch, all decisions and the exact projected bytes. The preview digest is domain-separated by contract version, purpose and representation; confirmation is explicit and matches the exact digest. The final function recomputes the preview from the supplied current fixture and refuses any stale approval or missing/unknown/denied evidence. A simulated regrant requires a new epoch. Projection contains only fixed version, purpose, representation, signal, synthetic marker and false clearance; no identities, paths, raw text, secret values or revision details. At most 256 bytes. This first narrow representation rejects partial/unknown coverage, restricted/unknown sensitivity and unknown signal, even if an explicit fictional confirmation exists.

The prototype is not an authorization system: Python objects/digests are not signatures or credentials, and a caller could supply an old snapshot or fabricate a confirmation. It is not connected to Config, SQLite, CLI, HTTP or the mock tool loop. No actual current-state source, monotonic epoch enforcement, revocation ledger, persistent grant, verified rights or dispatch exists. A future adapter must derive current facts from trusted state, not caller/model declarations, and atomically recheck scope, policy, actor, runtime identity, read/AI permission, rights, evidence and representation immediately before transfer and each tool/result. No use of old snapshot after revocation/regrant, no automatic retry/fallback, no transfer of historical evidence merely because it was saved. Even local inference requires explicit separate authorization. Until then Config.allows("ai", ...) remains false. 

## Later admission, not implemented

Define separate local runtime capability/identity and explicit user/administrator trust, exact model/artifact/license/endpoint identity, request purpose, workspace policy and source/evidence revision, approved representation, read and AI authorization, fresh scope/revision checks, data minimization, context limits, result/error validation and bounded retry/timeout/cancel. No source paths/raw DB or raw secrets supplied to inference by default; local endpoint is not inherently trusted. No cloud fallback. Local inference does not confer egress, export, review, archive or removal authority. No arbitrary model-defined tools, code, SQL, executable HTML or source operations. A real model evaluation requires an explicitly authorized suitable environment and reviewed artifacts, and must report quality against deterministic baseline, resource consumption, elapsed/throughput and human review cost; no model download now.

See FUTURE_SECURITY_CONTRACTS.md, PRODUCT_SPECIFICATION.md, C1_CHECKPOINT.md and DEVELOPMENT_PLAN.md revision 2.5. These contracts do not authorize installation or actual inference.


C2 synthetic-only engineering checkpoint accepted; see C2_CHECKPOINT.md for actual runtime admission gates and the decision to continue D independently. No live inference authorization.

## Package 3: offline hybrid gateway rehearsal

Package 2 synthetic restart checkpoint is accepted. Actual static-copy execution and full F1/FR-16–17 remain blocked by missing positive native effective-rights, relevant dependency completeness, metadata preservation and recovery evidence; do not extend fixed fixture features without a concrete requirement. Package 3 begins with one closed offline hybrid gateway rehearsal, reusing C2 projection admission and strict result validation. Separate minimal enum-only representation, explicit purpose/provider/model/revision/epoch/budget digest, default-disabled zero budget, atomic SQLite reservation before mock dispatch, consent recheck under lock, known usage settlement, unresolved holds retained across revocation/reopen, exact grant-bound cache and no automatic retries/fallback. Fixed in-process receiver of actual serialized bytes, no external endpoint, model, credentials or workspace data. CLI rehearsal uses an in-memory isolated ledger; concurrency/reopen tests use a temporary private fictional ledger, not the production v14 database. Seven regression methods including real concurrent reservations. No dependency or production schema changes. Exact-head CI pending.

See [HYBRID_GATEWAY_CONTRACT.md](HYBRID_GATEWAY_CONTRACT.md). This reuses the C2c fixture projection binding, not a local runtime or actual grant. C2d real model acceptance remains open and no real inference is authorized.

## Isolated real-model research authorization

Maintainer explicitly authorized the synthetic-only local CPU model experiment on GitHub Actions on 2026-12-06. Separate research workflow, exact llama.cpp b12867 CPU release hash and official Qwen2.5-0.5B-Instruct Q4_K_M GGUF at df5bf01389a39c743ab467d734bf501681e041c5 with exact SHA-256. MIT runtime and Apache-2.0 weights; retain notices and record license hashes. Public artifact acquisition only, isolated offline nonroot container with read-only rootfs, no host mounts, no credentials, no published port, 2 CPU/4 GiB/128 PIDs, 15-minute outer timeout. No production inference permission, arbitrary files or model integration. Compare exact generated TXT/Markdown v3 cases with current extractor, admit only complete permitted small text (2048 bytes); others abstain. Fixed grammar, bounded output, no retries, sanitized errors and kill/reap. Report quality, coverage, latency, throughput, memory and limitations. Actual results pending; no model adopted. See LOCAL_MODEL_EVALUATION.md. No changes to the existing synthetic contracts, Config or product API.
