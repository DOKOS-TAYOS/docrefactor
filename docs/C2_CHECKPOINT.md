# C2 synthetic engineering checkpoint

Reviewed 2026-12-06 at `903c9c466faf67a55ed72d301b711c1950ff1e2c`, `development/foundation`, PR #1 then open/unmerged. C2c exact-head push `47591392366` and PR `47591397198` passed 36/36 jobs. This checkpoint records synthetic engineering only; it did not accept FR-08–10, Phase 2, production or release scope.

## Accepted synthetic scope

- C2a validated a closed synthetic request/result contract with a fixed mock and no actual prompt or document data.
- C2b used finite fixture tools, bounded response rounds, cancellation/deadline handling, strict output validation and sanitized errors. Both workflows passed at `4401ec5962b3fcaff2dd64f61704ca6a76d4c52f` (`47588984855`, `47588986620`).
- The synthetic comparator at `ae49df54261fb99965c4b3d3e4c0692dcd807ae9` passed 36/36 jobs and three expected outcomes/reasons, with one abstention and no authority report per method. Four CI jobs measured 16.39–26.22 microseconds direct and 51.30–88.14 microseconds through the loop. Three scenarios validate this closed contract, not document/model quality.
- C2c implemented fictional-only typed admission/projection, exact digest confirmation and invalidation on revision/identity changes, with denied/unknown access and coverage/sensitivity abstention. Fixture state was not authenticated or fresh workspace state. No runtime, model, transport, persistence, CLI/API or AI capability was enabled.

## Runtime and data gates remain closed

Any future workspace admission needs trusted current actor/root/scan/review/policy state, independently bound purpose/runtime/model grants, exact digest approval, revalidation before every dispatch/result/retry, strict projection allowlists and bounds, and fail-closed handling of partial/unknown rights or sensitivity. Runtime/artifact provenance, license review, resource limits, real kill/reap behavior, no unexpected descriptors/credentials/network access, hostile-output handling and lifecycle/retention controls require independent evidence. Mock checks do not satisfy these gates.

The maintainer separately authorized a synthetic-only local CPU model experiment on GitHub Actions on 2026-12-06 using reviewed exact artifacts and an isolated offline nonroot container. The experiment completed; see [LOCAL_MODEL_EVALUATION.md](LOCAL_MODEL_EVALUATION.md) for its evidence and limitations. No model was adopted and no production inference, real-workspace use, cloud fallback or integration permission followed.

This checkpoint's old development sequence is superseded. Resume from [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md); preserve the restricted scope and open gates summarized in [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) and [V2_CONSOLIDATION.md](V2_CONSOLIDATION.md).
