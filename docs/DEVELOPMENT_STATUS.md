# Development status

## Current checkpoint

Package version remains `0.1.0a1`. On 2026-12-16 the maintainer accepted the restricted model-free evaluation scope for local Windows and Linux/WSL: read-only audit, bounded document analysis, bilingual deterministic queries and restricted planning. This is a scope decision, not a release or general production acceptance. The project is inactive for an extended period; no implementation increment is currently authorized. On resumption, follow [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md), refresh the remote default branch and CI, and inspect the applicable security contracts and exact code before proposing work.

The accepted scope preserves existing approved native derivative profiles and their limits and recovery anchors. It grants no new execution authority. Model inference, broad/native execution, live enterprise semantics, provider integration, release, signing and deployment remain deferred. Unknown or partial evidence never grants clearance.

## Latest change: startup credential hardening (2026-12-27)

CodeQL alert #3 was addressed in `serve`, `serve-setup` and `serve-demo`: credentials use hidden interactive input or an explicitly supplied environment value; `--prompt-token` clarifies the existing `--generate-token` alias and requires an operator-supplied token. Echo fallback, noninteractive prompts, invalid interactive values and conflicting explicit environment variables fail closed. An invalid demo token is rejected before workspace creation. Existing credential roles, loopback binding, validation, cookies, CSRF, throttling and requested JSON CLI output are unchanged.

Local Linux/Python 3.12 validation passed nine startup, four HTTP security and 39 API tests against the installed package. A pseudo-terminal smoke covered all three commands, hidden entry, no terminal disclosure, rejection of a wrong token, local login, and synthetic JSON check/scan/report/tree. Exact-head Windows/Linux CI is still required. No release or production acceptance is claimed.

## Proposed dependency security research (2026-12-28)

A draft research-only comparison prepares a hash-locked pypdf 7.4.2 candidate in a temporary copy of the exact 7.2.0 synthetic experiment. The committed production pin, parser guards and accepted native plan/copy/move code closures remain unchanged. Compare the historical ten and frozen 24 fictional fixtures per profile, excluding only timing and the intentionally non-deterministic encrypted fixture hash. Report drift in status, error, signal-class presence, fixture identity or license/dependency metadata; any drift requires review. Exact-head research CI is pending. This is not a new product profile or an implementation/release decision. A separate compatible versioning decision and independent legacy forward/rollback anchor revalidation remain required before production admission.

## Accepted engineering evidence

| Area | State and evidence |
|---|---|
| V2-A document understanding | A1–A3b are integrated engineering increments. Mixed-format batches, coverage reporting and the frozen 24-case PDF comparison are summarized in [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md). PDF candidate adoption remains deferred; independent operator acceptance and full format/privacy quality gates remain open. |
| V2-B optional local model | Model-free response work is scoped. No model is adopted or admitted for workspace data. Mock and isolated research do not authorize production inference or egress. |
| V2-C conversational organization | C1–C3 engineering is integrated with exact-head evidence; independent human acceptance remains pending. See [C1_CHECKPOINT.md](C1_CHECKPOINT.md), [C2_CHECKPOINT.md](C2_CHECKPOINT.md) and the contracts they cite. |
| V2-D organization | D1/D2 quality presentation and evaluation are integrated on fictional cases. Broader native authority remains deferred. |
| V2-E consolidation | E1–E3c are integrated. Formal SBOM schema validation and the candidate closure checklist were integrated with the restricted scope; distribution, release and signing gates remain separate. See [V2_CONSOLIDATION.md](V2_CONSOLIDATION.md). |

The restricted scope was integrated at `82ee77d96dc2ba9d7fc8d89562c32876dbdab504`. Post-integration CI `49622388181` (13/13), distribution `49622388327` (2/2) and synthetic research `49622388205` (6/6) succeeded. Both distribution jobs passed CycloneDX schema validation. Independent installed Windows/Linux evaluation recorded offline install and `pip check`, bilingual error handling, exact synthetic review behavior, disabled plan persistence, unchanged source fingerprints and session/server cleanup. Evidence is bound to the reviewed revision; this does not establish real-data acceptance or repeat unrelated historical trials.

## Open limits to preserve

- The supported product remains a restricted evaluation preview, not production-ready. Effective enterprise ACL/identity, malicious concurrent-source protection, broad format coverage, independent quality evaluation, full dependency/SBOM/license assurance, artifact authenticity and accessibility/operator acceptance are not all established.
- The PDF parser candidate is deferred. Do not retune on the same fixtures or treat partial extraction as clearance.
- Historical hosted Windows recovery failures `49382668882` and `49390490172` still have no confirmed root cause. Later successful runs did not reproduce them; strict process accounting was retained.
- No release, tag, publication, deployment, broader distribution, signing permission, real provider/model call, permanent deletion or new authority follows from the accepted scope.

## Historical detail

Earlier implementation logs and repeated per-PR test counts were removed from this rolling status page. Durable design decisions and acceptance evidence remain in the current [development plan](DEVELOPMENT_PLAN.md), [roadmap review](ROADMAP_REVIEW.md), [C1](C1_CHECKPOINT.md) and [C2](C2_CHECKPOINT.md) checkpoints, [V2 consolidation ledger](V2_CONSOLIDATION.md), and the specific contracts linked from those records. Do not treat old CI evidence as current-head validation.
