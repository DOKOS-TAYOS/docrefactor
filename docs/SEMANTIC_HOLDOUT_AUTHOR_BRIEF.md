# Independent fictional semantic holdout: author-only brief

Use this document alone when preparing a new independent packet, **only after the experiment protocol is approved**. Do not read the repository's predictor code, experiments, calibration examples, prompts, other evaluation documents, earlier samples or results. Do not ask for candidate-specific features or target terms. An author already exposed to those details cannot certify a blind packet. This brief contains the input schema, not a predictor or example corpus.

## Annotation task

Write short fictional documents with distinct invented organizations and document families. Label the primary document purpose, independent of placement, filename or reference context:

- `records`: Meeting minutes, decisions, approvals and administrative proceedings.
- `finance`: Budgets, forecasts, accounting, invoices and monetary transactions.
- `null`: genuinely ambiguous, mixed without a clear primary purpose, or insufficient evidence.

Include both English and Spanish, both categories in each language, genuine unknowns and simulated restrictions. Proposed packet size 48–64 (at least ten known admissible per locale); confirm the agreed size and split with the experiment coordinator before authoring. Include varied writing styles, paraphrases, negation, incidental references to unrelated purposes, clear and ambiguous intent, and benign instruction-like text. Do not mimic a particular algorithm or search for its weaknesses. Vary structural support independently of primary purpose, including absent, supportive, conflicting or unavailable context. All cases must be new fictional material, with no copied public examples, prior cases, real identifiers or real documents. Never use live workspaces. A second independent reviewer should resolve disagreements before freezing or retain null.

## Exact case schema

Author a JSON array, each object with exactly these eight fields:

| Field | Type and allowed values |
|---|---|
| key | unique string matching `c[0-9]{3}` |
| organization | unique invented ID matching `org-[0-9]{3}` |
| family | unique invented ID matching `family-[0-9]{3}` |
| locale | `en` or `es` |
| content | unique, nonempty printable plain text, at most 2048 UTF-8 bytes; no square brackets, angle brackets, backticks or backslashes |
| supporters | list of up to eight distinct choices from the supporter list below |
| links | null (no reference observation) or list of up to eight choices from the link list below, repetitions allowed |
| restricted | JSON boolean, simulated restriction (not a label) |

Supporter choices: `work/agenda.txt`, `work/protocol.txt`, `work/cost.csv`, `work/revenue.csv`, `ledger/cost.csv`, `ledger/revenue.csv`, `archive/agenda.txt`, `archive/protocol.txt`.

Link choices: `agenda.txt`, `protocol.txt`, `cost.csv`, `revenue.csv`, `missing.txt`, `../ledger/cost.csv`, `../ledger/revenue.csv`, `../archive/agenda.txt`, `../archive/protocol.txt`, `agenda.txt#section`.

Labels are a separate JSON object, mapping every key exactly once to `records`, `finance` or JSON null. Label restricted cases according to purpose too; restriction is not a negative label. Check groups, near-duplicate content, both languages, label consistency, category balance and restrictions before handoff.

## Freeze and handoff

The authoring reviewer keeps cases and labels private, outside the repository. Do not inspect predictor code even for schema validation. Give the trusted local evaluation coordinator the independently authored case and label files only after completing review; the coordinator applies the existing freeze_cases/freeze_labels validator and records both commitments, reviewer provenance and chronology before any predictions. A validation rejection may be corrected before predictions without seeing predictors or results; after freezing, neither labels nor cases may be altered to improve results. Retain private files and commitments separately. Report any prior exposure, disagreements or other protocol deviation explicitly. Digests do not prove blindness or author independence. Only aggregate results may leave the local private evaluation environment; no cases, labels, per-case outputs or raw document text in remote CI, commits or chats. Agent participation is not human acceptance.
