# C2 synthetic engineering checkpoint

Reviewed 2026-12-06 at 903c9c466faf67a55ed72d301b711c1950ff1e2c, development/foundation, PR #1 open/unmerged. C2c validated at 903c9c466faf67a55ed72d301b711c1950ff1e2c (push 47591392366, PR 47591397198; 36/36 jobs). All four core logs 145898357997, 145898358049, 145898357995 and 145898357956 report 306 discovered tests and seven projection regressions passing.

## Accepted scope

- C2a: closed synthetic request/result validation, fixed mock, no actual prompt/data.
- C2b: finite fixture tools, bound response rounds, cancellation and cooperative deadline, strict output validation and sanitized errors. Both workflows passed at 4401ec5962b3fcaff2dd64f61704ca6a76d4c52f (47588984855, 47588986620).
- Synthetic comparison: ae49df54261fb99965c4b3d3e4c0692dcd807ae9 (47589505017, 47589509212), 36/36 jobs, 3/3 expected outcomes/reasons, one abstention and zero authority reports per method. Median 16.39–26.22 µs direct vs 51.30–88.14 µs loop across four CI jobs. Three scenarios exhaust this closed contract, not a document/model quality corpus; see LOCAL_INFERENCE_CONTRACT.md.
- C2c: fictional-only typed admission/projection, explicit exact digest confirmation, revision/identity invalidation, denied/unknown access and coverage/sensitivity abstention. Supplied fixture state is not actual authenticated or fresh workspace state. No runtime, model, transport, persistence, CLI/API or Config AI capability enabled.

C2d remains blocked by absence of a separately authorized suitable environment and reviewed runtime/model artifacts; the synthetic checkpoint is not FR-08–10/Phase 2, production or release acceptance. No download, paid call, cloud fallback or integration authorization. Preserve C1_CHECKPOINT.md deferred ledger.

## Real-workspace and runtime acceptance ledger (design only)

| Gate | Required implementation and negative evidence before enabling |
|---|---|
| Trusted state and identity | Derive actor/workspace, root/source native identity, current finalized scan, evidence/review revision and policy from authenticated scoped service, not caller/model declarations. Deny missing/changed root, stale scope/scan/review, incomplete observations; effective ACL and rights must be positively established, not inferred from historical metadata. |
| Independent authorization | Dedicated local AI purpose/representation/runtime/model grants, exact digest approval, actor and source binding, monotonically protected revision/epoch and revocation/regrant, independent freshness anchor including staged restore. Keep Config.allows("ai", ...) unsupported until implemented and tested. Deny revoked, replayed, forged, cross-actor/root/workspace and outdated grants. |
| Projection | Explicit allowlist and size/token bounds; no raw paths/content, DB, raw secrets, uncontrolled prompts, identifiers or unrelated context by default. Separate partial coverage/unknown/conflicting sensitivity and rights from approval; do not infer clearance or accept arbitrary tool arguments. Approved representation/version and exact projected digest required. |
| Dispatch and concurrency | Single trusted local-only admission boundary binds runtime, artifact and approved data; revalidate before every dispatch/tool result and retry; coordinate policy changes with dispatch so approval cannot silently survive invalidation. Already returned data cannot be recalled. No external URL, endpoint redirects or cloud fallback. |
| Transport/isolation | Reviewed runtime/artifact/license/provenance, bounded input/output and memory/process limits, real kill/reap and cleanup on timeout/cancel, no unexpected descriptors/credentials/network/host file access, hostile output and crash tests on each supported platform. Cooperative mock checks are insufficient. |
| Result and lifecycle | Strict request/version-bound typed output, sanitized diagnostics, no arbitrary execution, no model-written effective labels/policy, no persistence without separate retention/access design, no authority escalation via history/error/tool results. |
| C2d model acceptance | Explicitly authorized isolated CPU/GPU environment and exact reviewed artifacts; evaluate chosen local runtime/model on independently labeled representative synthetic gold corpus vs deterministic baseline. Report coverage/abstention, per-format/locale/category accuracy, latency/throughput/memory, human review effort and limitations; no claim from mock timings. |

## Development sequence

Continue D deterministically: first scoped taxonomy assessment, then separately approved durable versioned taxonomy/naming context, explicit scoped re-entry and reapproval, authenticated bounded tools/results and browser acceptance. Free-form notes remain inert and never effective policy. E1 model-free immutable plan preview follows; no source writes. C2 real-model evaluation can resume only after the above acceptance gates and explicit resource authorization. No automatic integration of PR #1.

Package 3 has begun the separate offline gateway rehearsal, with actual serialized fictional payload, exact synthetic consent, reservation/settlement and cache isolation. See HYBRID_GATEWAY_CONTRACT.md. No change to real-workspace/runtime acceptance gates.

## C2d authorization update (2026-12-06)

Maintainer explicitly authorized the synthetic-only local CPU model experiment on GitHub Actions on 2026-12-06. Separate research workflow, exact llama.cpp b12867 CPU release hash and official Qwen2.5-0.5B-Instruct Q4_K_M GGUF at df5bf01389a39c743ab467d734bf501681e041c5 with exact SHA-256. MIT runtime and Apache-2.0 weights; retain notices and record license hashes. Public artifact acquisition only, isolated offline nonroot container with read-only rootfs, no host mounts, no credentials, no published port, 2 CPU/4 GiB/128 PIDs, 15-minute outer timeout. No production inference permission, arbitrary files or model integration. Compare exact generated TXT/Markdown v3 cases with current extractor, admit only complete permitted small text (2048 bytes); others abstain. Fixed grammar, bounded output, no retries, sanitized errors and kill/reap. Report quality, coverage, latency, throughput, memory and limitations. Actual results pending; no model adopted. See LOCAL_MODEL_EVALUATION.md. This supersedes the earlier lack of experimental resource authorization only; all real-workspace and runtime production admission gates remain unaccepted.

First real-model synthetic experiment completed; see LOCAL_MODEL_EVALUATION.md for exact evidence and the narrow credential-only follow-up. Workspace admission remains blocked, model not adopted. No change to production capability.
