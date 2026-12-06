# C2 local intelligence contract (initial synthetic-only slice)

This is the first bounded step toward FR-08–10 and FR-12–14. Model-free mode remains default. No actual model, endpoint, user prompt, workspace retrieval, model tool, cloud or source writes are enabled. Config.allows("ai", ...) remains unsupported and must not be changed merely to enable mocks.

## C2a: closed synthetic request and result

The initial internal mock contract uses a closed enumeration of fictional scenarios and a fixed task (review attention). Request ID binds contract version, scenario and task with canonical SHA-256. It accepts no document bytes, paths, free-form prompt, endpoint, actor, workspace or actual data. Strict UTF-8/JSON result envelope capped at 4096 bytes, exact keys/types, matching request ID and closed outcome/reason enums. Invalid outputs fail with fixed codes; no raw response is logged. Mock output is a suggestion only; even "no_signal" must not imply clearance, complete coverage or authorization. No automatic labels/reviews, source writes or persistence. In-process mocks are trusted test code, not a sandbox or inference provider.

Next C2b: finite synthetic tool enum and request-bound calls, bounded tool rounds and result size, cancellation and deadlines checked around each step, malicious/malformed outputs rejected. A trusted mock can cooperate with cancellation; a future subprocess/transport needs real termination and cleanup evidence, not merely a time check after returning. No mock tool reads actual workspaces. Measure deterministic baseline and mock behavior on independently labeled fictional fixtures, not a claimed model accuracy benchmark.

## Later admission, not implemented

Define separate local runtime capability/identity and explicit user/administrator trust, exact model/artifact/license/endpoint identity, request purpose, workspace policy and source/evidence revision, approved representation, read and AI authorization, fresh scope/revision checks, data minimization, context limits, result/error validation and bounded retry/timeout/cancel. No source paths/raw DB or raw secrets supplied to inference by default; local endpoint is not inherently trusted. No cloud fallback. Local inference does not confer egress, export, review, archive or removal authority. No arbitrary model-defined tools, code, SQL, executable HTML or source operations. A real model evaluation requires an explicitly authorized suitable environment and reviewed artifacts, and must report quality against deterministic baseline, resource consumption, elapsed/throughput and human review cost; no model download now.

See FUTURE_SECURITY_CONTRACTS.md, PRODUCT_SPECIFICATION.md, C1_CHECKPOINT.md and DEVELOPMENT_PLAN.md revision 2.5. These contracts do not authorize installation or actual inference.
