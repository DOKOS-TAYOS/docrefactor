# L2b generated-only recovery proposal for explicit approval

Status: proposed, not authorized. This narrows the next implementation and native experiments. It does not permit actual user-document backup, general CLI/API access, source mutation or L3 execution.

## Proposed experiment boundary

- Purpose: verify isolated backup and restoration of newly generated fictional regular files only, not the existing operator's documents or active application state.
- Max 32 files, 16 MiB per file, 64 MiB total logical bytes, at most 8 relative path components per file. Select an explicit immutable manifest; use exact source and destination bindings, not arbitrary paths. Reject overflow and changed size/revision. Reserve sufficient space for both copies and manifest/metadata overhead before execution; report insufficient space, not optimistic admission.
- A fresh generated workspace per experiment on a trusted local Linux or Windows volume, non-elevated recovery principal, independently enforced read-only source. Two separate, newly created private destinations outside all source/state roots, with verified identity and isolation. No existing destination, network filesystem, junction/reparse point, symlink, hardlink, mount/alias ambiguity or concurrent external modification. Use native verified handles and exclusive creation; no silent path substitution.
- Proposed retention: only generated fixtures, private to the experiment principal for the lifetime of the test; no artifact upload or source-content logs. Normal disposal of the entire disposable test environment by its owner after recording sanitized evidence, not product-driven deletion or automatic cleanup of ambiguous outputs. For interrupted or failed attempts, preserve private incomplete state until the environment owner explicitly disposes of it. Production retention is entirely out of scope.
- Proposed time budget: 60 seconds cooperative per phase and a separate 120-second external process watchdog for synthetic tests. A deadline is not a storage durability guarantee; kill/reap and interruption reconciliation must be independently tested.

## Native profile, subject to acceptance

| Platform | Required comparison for this first profile | Refuse if present or not demonstrably supported |
|---|---|---|
| Linux | Bytes, length, UID/GID, mode, POSIX access ACL (including verified absence), modification time at the supported native resolution | Nontrivial additional xattrs, security labels, file flags, sparse layout, unsupported timestamps or required metadata, cross-device aliases |
| Windows | Bytes, length, owner/group/DACL including relevant inheritance semantics, supported file attributes, creation and modification times at native supported resolution | Alternate data streams, SACL/integrity-label requirements not verifiably preserved, EFS/compression/sparse/reparse, unsupported attributes or metadata |
 
Classify access time, status-change time, birth time, directory metadata, ACL inheritance and native resolution explicitly before implementation; do not assume they are reproducible or claim complete preservation. If any required metadata cannot be enumerated or reconstructed without elevation, abstain. A copied security digest is not a reconstructable ACL. The first experiment may therefore reject many files, including all files on an unsupported platform. A platform skip is not acceptance.

## Delivery sequence after approval

1. Implement bounded admission and manifest binding for this exact generated profile, native read/create rights and source/destination identity checks, independent expected fixture evidence. Keep reusable interfaces internal until accepted.
2. Implement exclusive private backup streaming and metadata representation, verified reread, incomplete/verified state and native durable publication. Test A01–A07 and B01–B04 in L2_RECOVERY_ACCEPTANCE_DESIGN.md. Do not equate process restart with power-loss assurance.
3. Implement separately confirmed isolated restore only from verified backup, with independent byte and required metadata comparison. Test R01–R06 and T01/P01, including denial, interrupted process, altered manifest and changed destination.
4. Record native evidence for both platforms. Any unsupported or skipped mandatory capability blocks that platform. L1 independent acceptance remains required; no L3 or actual user-data grant from success here.

Explicit maintainer approval is needed for this particular generated-only scope, limits, private persistence and retention profile before implementing generalized backup or running the experiment. Native metadata class details, actual OS principal and durability acceptance must be established before a positive result, not bypassed by that approval. Until then continue independent non-writing work. No new model or paid service is part of this proposal.
