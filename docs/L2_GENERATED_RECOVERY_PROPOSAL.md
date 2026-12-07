# L2b generated-only recovery proposal for explicit approval

Status: generated-only experiment profile explicitly approved by the maintainer on 2026-12-07; native admission and acceptance remain incomplete. This narrows the next implementation and native experiments. It does not permit actual user-document backup, general CLI/API access, source mutation or L3 execution.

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

Explicit maintainer approval of this particular generated-only scope, limits, private persistence and retention profile was received on 2026-12-07. Generalized backup of actual documents remains unauthorized. Native metadata class details, actual OS principal and durability acceptance must be established before a positive result, not bypassed by that approval. Proceed in bounded increments without bypassing the native evidence gates. No new model or paid service is part of this proposal.

## L2b generated-only manifest and native prerequisite observations

The maintainer explicitly approved the generated-only L2b proposal on 2026-12-07, including its scope, numerical limits, isolated private persistence and test-lifetime retention. This does not approve any real documents, source mutation, general CLI/API backup, L3 or release. PR #52 integrated at `4ee22ef00b7b9a24162486b5da01e3edb69b6f7c` after exact-head CI 47855860081 (12/12) and synthetic research 47855860034 (6/6); browser 146756510567 passed 21/21.

First L2b increment: `generated_recovery.py` binds the approved count/size/depth/time limits, portable nonambiguous relative paths, independent expected fixture byte digests, source revision digests, exact opaque context and destination bindings to an immutable canonical manifest. Recompute the manifest for exact review binding; this is not authenticated authority. Linux checks actual pre-opened descriptors for regular single-link source, read-only handle and mount, revision, sparse/layout and additional xattr observations; private parent identity, native process create-access observation and absent fixed child. No source bytes read, no new output or persisted manifest, no API/CLI, no external traffic or dependencies. Native path provenance, disjointness, source mount setup, ACL reconstruction, file flags, capacity, durable publication and Windows native evidence remain open. Linux and Windows core tests exercise limits, changed bindings and explicit platform abstention; the Linux-specific cases use synthetic writable temporary directories and deliberately cannot positively admit them. No positive native acceptance or recovery success is claimed. Exact-head CI pending.

Next: complete independently enforced generated-only source and destination scope/identity checks, bounded native metadata/rights/capacity observations and a non-elevated native experiment harness. Then implement exclusive backup streaming, durable incomplete/verified state and separately confirmed isolated restore per L2 acceptance design. No additional maintainer scope approval is needed for this specific approved profile; all native evidence and L1 gates still apply.

## L2b fixed generated workspace scope

PR #53 accepted at `3f1385a885be70bc9fbc03db61dda62ce3a21651` (CI 47857727933, 12/12; research 47857727808, 6/6), merged at `9302d7a2afe3a9d4997ac37b213bf52abe7fdc9d`. Linux job 146763157136 passed all six new tests; Windows 146763157126 passed four and explicitly skipped two Linux descriptor tests. Native Windows acceptance remains open.

Second L2b increment: internal `generated_recovery_scope.py` checks a fixed disposable workspace descriptor, exact source and parent bindings, absent backup/restore children, absent state child, and descriptor-relative no-follow path traversal. Linux procfs mount IDs detect nested mounts including same-device bind mounts; O_PATH pins regular single-link files before reopening the verified handle. No byte reads or writes. A conservative preliminary two-copy capacity/inode observation includes per-file allocation rounding and 1 MiB per-copy metadata allowance; it is not a reservation, quota guarantee or proof of durability. Scope provenance, external aliases, native metadata reconstruction, read-only mount setup, actual capacity reservation, Windows evidence and native durable publication remain blockers. Four additional synthetic regressions; exact-head CI pending. No new dependencies or workflows.

Next: implement native metadata representation and independently generated read-only mount/private destination harness, including explicit unsupported metadata refusal. Then integrate the exclusive backup stream and verified completion only behind actual admission, followed by isolated restore. The approved experiment remains the only persistence scope.
