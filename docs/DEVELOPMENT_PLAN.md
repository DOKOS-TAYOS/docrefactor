# DocRefactor development plan, revision 4.0: pilot first

**Date:** 2026-12-13. Maintainer directive: deliver a useful bounded pilot before further advanced development. This is a delivery priority and evaluation scope, not production release authorization or waiver of safety requirements.

## 1. Pilot scope (feature freeze)

A single local operator using the fixed fictional demo, on Windows or Linux, must be able to install the model-free preview, open the authenticated local interface, inspect inventory, review document evidence and duplicate candidates, approve a manual taxonomy, create an editable saved reorganization draft and compare current/proposed trees. The audit/planning pilot never moves source files. A separate experimental Linux-only extension demonstrates an actual reversible operation on a fresh isolated generated standalone derivative, with the existing backup/restore/forward/inverse approvals and exact code fingerprint. Native Windows execution is NOT part of this restricted pilot; keep the full product requirement open, not accepted. No original-source changes, real data, automatic clearance, paid service, external egress, live connector or model.

Use the current installed preview (0.1.0a1); do not change versions just to mark progress. Prior engineering evidence: #140 exact-head CI and independent non-root WSL 28/28 for the bounded Linux derivative; #149 exact head 738ed8674ad9f928618f761194da424cace3916b CI 49141541374 (13/13), distribution 49141541392 (2/2), integrated at 09ad610e8a6bc871caea9ec6977be1ca64802bc2. Current installed wheel review, correction, unchanged source fingerprint, 20 inventory cases, 276 family comparisons and 100k-file scale passed on both platforms. This is sufficient engineering baseline to stop adding optional functionality; not independent pilot acceptance.

## 2. Exactly one delivery track

| Gate | Deliverable / exit condition |
|---|---|
| A. Obtain a runnable pilot | One offline wheelhouse per verified Windows/Linux Python 3.12 runner, short Spanish instructions, independent fictional demo verifier, source revision and hashes. Build from the existing distribution job; do not upload logs, workspace, state or credentials. Temporary GitHub Actions trial artifact only, not a Release. Exact-head CI and distribution must pass before use. |
| B. Run the pilot | Follow [PILOT_START_ES.md](PILOT_START_ES.md), perform the seven concrete tasks, compare initial/final fixture fingerprint, log out. Linux reversible extension follows the current [operator guide](OPERATOR_GUIDE_ES.md#recorrido-m1-actual-auditoría-borrador-y-derivada-reversible) from a matching reviewed checkout; native preflight refusals stop the extension, not read-only audit. No test on real documents. |
| C. Fix and accept | One independent consolidated operator session. Fix only reproducible blockers preventing a pilot task, in one coherent batch if possible. Recheck affected behavior and current-head CI. Record explicit maintainer acceptance of the restricted pilot and any limitations. Stop when tasks pass and acceptance is recorded; no additional PR merely to accumulate tests, heuristics or documentation. |

If CI is already running on the current candidate, inspect it; do not open more feature PRs while waiting. If a necessary independent task cannot be performed through the current tools, give the maintainer the runnable artifact and a single short checklist rather than inventing acceptance or creating substitute tests. Local readiness is not human acceptance. Release/distribution beyond this temporary maintainer evaluation needs its own security/license/provenance and scope decision.

## 3. Deferred until pilot acceptance

All product FR-01–22 remain authoritative in [PRODUCT_SPECIFICATION.md](PRODUCT_SPECIFICATION.md); the former full roadmap is preserved in Git history. Stop new Windows native isolation experiments (#133 remains unmerged; [review](WINDOWS_ISOLATION_REVIEW.md)), larger movement batches, additional format/semantic classifiers, local model experiments, natural-language analytics, enterprise/SMB/Graph/Drive, exports and million-file scale. No additional dependencies, privileges, broader recovery or release authorization. Prior independent acceptance of bounded Linux and fixed generated cases stays exactly as documented in [STATE_RECOVERY_AND_RETENTION.md](STATE_RECOVERY_AND_RETENTION.md). Keep former model authorization/budget and failed quality evidence in SEMANTIC_CLASSIFICATION_EVALUATION.md; do not resume model work.

## 4. Resume

Read AGENTS.md, this plan, latest DEVELOPMENT_STATUS.md and applicable contracts. Confirm current remote head, exact-head CI and reviewed PR diff. Incremental integration authorization remains limited to reviewed current-head development PRs under protections, not new capability or release. The restricted pilot is the only active milestone; preserve all earlier journal identities and independent anchors. Record verified evidence in DEVELOPMENT_STATUS, not duplicate it here. The preceding [revision 3.07](https://github.com/DOKOS-TAYOS/docrefactor/blob/09ad610e8a6bc871caea9ec6977be1ca64802bc2/docs/DEVELOPMENT_PLAN.md), [PRODUCT_ACCEPTANCE_REVIEW.md](PRODUCT_ACCEPTANCE_REVIEW.md) and [ROADMAP_REVIEW.md](ROADMAP_REVIEW.md) preserve full-product requirements and historical gates; revisit them only after pilot acceptance.

