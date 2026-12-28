# C1 restricted-preview checkpoint

Reviewed 2026-12-06 at `45b2a1a1551355c1aa3a562f70bfad6add195308`, `development/foundation`, PR #1 then unmerged. Exact-head push `47587563448` and PR `47587566847` completed their 18-job matrices. C1 engineering was accepted; the original Phase 2, production and release gates were not. No merge or release authorization followed from this checkpoint.

## Accepted evidence

- The v3 synthetic corpus had 55 cases across supported formats/locales and invalid, hidden and unsupported inputs. It is not representative real-world ground truth.
- Extraction used explicit digest-bound durable batches, atomic checkpoints, stale retry protection and bounded historical evidence/graph coverage. Unknown coverage never became clearance.
- Family comparison covered 276 labeled pairs. Isolated RapidFuzz results were equivalent to the lexical/trigram comparator and about 13% faster on the small warmed corpus; human designation and the existing threshold were retained.
- Isolated Office/PDF comparisons did not justify parser adoption. The additive pypdf candidate improved credential recall from 20% to 60% on ten fictional files only; it was not an independent parser evaluation.
- PII comparator research covered lexical/context checks, phonenumbers POSSIBLE/VALID and explicit name/address fields. It did not establish general NER or production detection; measured entity precision/recall was insufficient to replace conservative production signals.
- Linux Landlock/seccomp probes covered opt-in bounded synthetic profiles. The default remained nonconfined and Windows had no equivalent assurance. These probes did not establish whole-host isolation.
- MarkItDown 0.1.10 and Presidio 2.2.366 artifacts/notices/advisories were reviewed in isolated acquisition; neither was installed or executed. Provenance/notice gaps remained.

## Deferred gates

Before adoption, broad parser/NER/reference alternatives need exact artifact, license, provenance and dependency review; independent labels; format/locale coverage; accuracy, abstention and resource measurements; and bounded execution. Host-level isolation, effective ACL/identity and malicious concurrent-source handling remain prerequisites for untrusted or live enterprise data. Model runtime, artifacts and quality need separate authorization and acceptance. A0 integration, broader planning/execution, retention deletion, exports and provider credentials remain separate decisions.

The next-step sequence written in this 2026-12-06 checkpoint is historical. Resume from the current [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md), not this old sequence. Current product scope and later consolidation are recorded in [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) and [V2_CONSOLIDATION.md](V2_CONSOLIDATION.md).
