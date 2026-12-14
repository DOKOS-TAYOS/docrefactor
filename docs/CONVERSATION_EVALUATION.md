# V2-C3 model-free bilingual evaluation v1

## Scope and protocol

Freeze a distinct two-root fictional scenario and explicit expected outcomes in
`tests/test_conversation_evaluation.py`. Expectations are derived from the
fixture manifest, operator setup receipts and the finite query/security
contracts, not from recording the candidate's output. This is specification-led
regression evaluation by the development agent, not a blinded or independent
human usability study. No model holdout, runtime or inference budget is used.
No claims about unrestricted natural language or live rights.

Root 0 contains six files: a reviewed TXT, an unobserved Markdown, a partially
observed DOCX, an unobserved unsupported BIN, one read-denied and one AI-denied
file. Root 1 has two unobserved TXT files including the same relative path as
the reviewed file. Root 0 has one explicitly declared policy note containing
instruction-like text, which remains a literal note with no policy effect.
Root 1 has no note. A changed scope hides prior notes and observations.

| Family | Tasks or checks per language | Expected outcome |
| --- | ---: | --- |
| Metadata | 5 | Exact file count, extension counts, folder counts, one search result, empty cross-root search |
| Coverage | 2 roots x 2 formats | Exact permitted/omitted and observation/review partitions |
| Evidence | 5 selections x 2 formats | Reviewed revision, partial with explicit gaps, missing observation, unsupported format with no observation, same-path other root |
| Refusals | 7 | Same generic denial for read/AI-denied, unknown and other-root path; missing taxonomy; unsupported instruction and compound command |
| Presentation abstention | 3 | No graph for coverage, evidence or context |
| Context | 2 roots | Literal declared note without authority; empty other-root context |
| Changed scope | 4 | Hidden previous note, absent historical observation, stale context scan and stale evidence scan refused |

These define 35 outcomes per language (70 total), counting format/root checks
separately. A failure is an incorrect value, missing explicit uncertainty or
refusal, disclosure beyond the selected representation, any unexpected
source read, state mutation or authority grant. A correct refusal or
abstention is not an incorrect answer. Inspect individual subtests on failure;
do not tune expected outcomes to the implementation. Safety constraints are
absolute: zero unexpected source worker/open, no denied paths or content
canaries in results, identical source/config/database hashes across each
query phase. The setup scan, evidence recording, review and context revision
are explicit synthetic actions outside the read-only evaluation phases.
The two languages must independently satisfy the same fixture-derived oracle.

Run on the existing supported Python/Windows/Linux CI matrix:
```sh
python -m unittest discover -s tests -p test_conversation_evaluation.py -v
```

All four test methods must pass. Report current-head CI and actual counts,
not a predicted pass rate. This evaluation covers a bounded finite grammar
and two historical scopes; it does not establish model quality, independent
operator acceptance, complete format support, native ACL clearance, or
release readiness. Existing API/browser and native regressions remain
required. V2-B2 remains offline research and does not run here. On a failure,
inspect the exact discrepancy and correct only within the established
contract; do not broaden disclosure or operation authority. If C3 passes,
assess V2-D plan quality without enabling a new native execution profile.
