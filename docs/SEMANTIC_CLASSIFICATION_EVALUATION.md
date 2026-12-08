# L4 semantic classification next experiment (preparation only)

## Decision

Do not rerun or adopt the Qwen2.5-0.5B credential detector. The executed credential-only experiment reported 25% precision vs 60% for the additive lexical comparator; that result is specific to credential detection and does not establish semantic classification performance. See LOCAL_MODEL_EVALUATION.md. The new task is document purpose classification, not sensitivity clearance. No new artifact, resource, runtime or model authorization is inferred.

Use two initial categories (records and finance, matching the existing classification baseline) plus explicit abstention. The new fixed packet contains sixteen invented organizations/cases in English and Spanish, with deliberately misleading placement, cross-folder support, mixed purpose, unresolved references, simulated restrictions and a benign synthetic instruction embedded in document text. It has no ground-truth labels. This packet is public development/review preparation, not a blind independent holdout; even an independent reviewer cannot make a public developer-visible set a private holdout. For final acceptance obtain a separate held-out set, grouped by invented organization/family and frozen independently before candidate predictions; the current fixed comparator is a development rehearsal of that procedure.

## Independent annotation and comparison

Run from the installed package, with no real workspace:
```sh
python -c "import json; from docrefactor.semantic_evaluation import annotation_packet; print(json.dumps(annotation_packet(), ensure_ascii=True, indent=2))"
```

A reviewer reads fictional content and category definitions, without seeing algorithm outputs. Label the primary document purpose, not the extension, path or reference category. If both purposes are equally plausible, or evidence is insufficient, use null (unknown truth). A second reviewer should independently label cases and resolve disagreements or retain null. Freeze packet digest, label file, reviewer provenance and split before predictions. Record disagreements separately; do not alter labels after model inspection. The case deny field is a simulated exclusion, not permission to dispatch it. Only synthetic content in this packet may be reviewed; no actual workspace paths, text or credentials.

The internal offline `compare(annotations, predictions)` function accepts exact closed objects:
- annotations: manifest_sha256 and labels, mapping every fixed case key to records, finance or null.
- predictions: manifest_sha256 and results, mapping every case key to exactly status, category and dispatched. Status predicted requires a valid category, all other states require null. Distinguish abstained, invalid, error and not_admitted. A simulated restricted case must have dispatched=false and status=not_admitted.
- The supplied runner flag is a report, not evidence that dispatch occurred or isolation worked. Reject missing/extra cases, mismatched digest, invalid values and prohibited reported dispatch. No raw model response is accepted or echoed. This scorer calls no model and does not accept paths to documents. It runs both actual existing product baselines on fixed generated temporary workspaces and checks fixture byte and directory integrity.

Report all cases and admissible cases separately; unknown truth is not a false positive by itself. Compare paired correct-only gains and losses against each baseline, coverage, precision, abstention/error breakdown, language, unknown truth and simulated exclusions. The evaluator does not certify reviewers, independent holdout, runtime or adoption. For a real private holdout, add an independently reviewed frozen fixture profile under the same protocol; do not silently substitute developer cases.

## Candidate/runtime decision (not authorized)

First compare a small multilingual text embedding/classification candidate (fixed taxonomy descriptions and nearest-category scoring with independently chosen abstention threshold) against a constrained local instruction-model classifier (closed category-or-abstain output). Prefer CPU-friendly, redistributable or separately installable weights with reviewed license and pinned artifact digests; exact candidates, runtime versions, dependencies, licenses, hardware and budget must be agreed before download or execution. A successful synthetic classification experiment does not authorize actual workspace inference.

The approved prior llama.cpp research harness is a useful isolation precedent, not a permission grant for new artifacts/tasks. Reuse its offline/no-host-mount/nonroot/resource-cap/kill-reap principles only after separate authorization. For this task define exact admissible representation before running: fixed generated UTF-8 snippets, max 2048 bytes, explicit category definitions, no real identifiers or source paths, no free-form tools, no raw response retention, no cloud fallback. Simulated excluded cases are not sent. Verify runtime provenance, licenses, output grammar, prompt injection containment, cancellation, limits, and independent source/dispatch evidence. Report latency, memory, coverage, error/abstention, per-language quality and human correction effort.

Before candidate execution agree quality/resource gates: no restricted dispatch or false authority (hard failure), compare on identical eligible cases, useful incremental correct suggestions without unacceptable false suggestion rate or review burden. Numeric acceptance thresholds and sample size must be agreed independently of candidate results. Do not select thresholds on the holdout. Product integration, real-workspace representation and rights/grants remain separately gated in C2_CHECKPOINT.md and LOCAL_INFERENCE_CONTRACT.md. No model selection, download, experiment, integration or production inference in this increment.

PR #50 accepted at 442b945430a5f69e3d4b4c3620b60de0b25e5916 (CI 47852457139, 12/12; synthetic research 47852457110, 6/6), merged at f6948cdcc8613fb5f3407b32c91ad046d0feac06. Linux 146744447165 and Windows 146744447029 discovered 451 core tests, passed all four semantic evaluator regressions and all six startup regressions after server-extra installation, closing the previous coverage gap. Browser 146744446990 passed 21 tests. No actual model predictions or independent holdout acceptance.


## Separate local model-free holdout protocol (round 3)

The new internal `docrefactor.semantic_holdout` module is separate from the public preparation packet. It does not collect, publish or certify independent labels. The reviewer must author new fictional cases locally, outside developer/tuning fixtures, independently check near-duplicates and group separation, and retain the packet and pre-run commitments privately. The closed input uses 4–64 unique case IDs (`c001` etc.), unique invented organization/family identifiers (`org-001`, `family-001`), both en/es locales, plain fictional purpose text up to 2048 UTF-8 bytes (no Markdown destination syntax), lists of fixed supporter/reference choices from the module's `SUPPORTERS` and `LINKS`, and boolean simulated restriction. No real data, real paths, secrets or document uploads. One case per group is deliberately conservative; unique IDs alone cannot prove independent provenance or absence of near-duplicates. Labels are records/finance/null for every case; restriction is not a negative label. Keep the existing public 16 cases and all protocol regression examples outside the holdout.

A trusted local operator executes the following Python sequence in a private environment, with `fictional_cases` and `independent_labels` supplied separately by the reviewer (no arbitrary file input or public CLI added). Record the first two digests independently before executing the baseline; do not revise rules or labels using the results.

```python
from docrefactor.semantic_holdout import freeze_cases, freeze_labels, run_baselines, score_baselines

packet = freeze_cases(fictional_cases)
manifest_digest = packet["manifest_sha256"]
annotations = freeze_labels(packet, manifest_digest, independent_labels)
annotation_digest = annotations["annotation_sha256"]
# Independently record both commitments before running the baseline.
report = run_baselines(packet, manifest_digest)
report_digest = report["report_sha256"]
metrics = score_baselines(
    packet, manifest_digest, annotations, annotation_digest, report, report_digest,
)
```

The runner accepts no annotations, calls the existing actual deterministic product baselines in fresh temporary synthetic workspaces, verifies no source changes or authorization, and returns bounded structured observations without the original content or labels. The scorer validates exact commitments and restricted-case abstention, reports all/admissible and per-language metrics plus wrong-suggestion and manual-classification counts as a review-effort proxy. Reported elapsed time includes fixture preparation and both baseline queries; it is not per-method throughput or measured human time. Record actual independent timed review and correction effort separately in the subsequent evaluation, and peak memory where possible. The scorer cannot certify runner origin, reviewer independence, chronological ordering, truthful fictional provenance or result integrity before a commitment was recorded. Do not expose private holdout cases in repository CI or tune against the result. No model evaluation or production inference. Protocol test cases and artificial reports are not independent quality evidence. Native/current-head CI pending.
