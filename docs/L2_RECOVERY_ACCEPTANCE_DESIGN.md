# L2 source-content recovery acceptance design

**Status:** proposed acceptance design only, 2026-12-07. Not a capability specification approved for implementation, authorization to retain source bytes, or evidence that these tests pass.

Related: [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md), [FUTURE_SECURITY_CONTRACTS.md](FUTURE_SECURITY_CONTRACTS.md), [NATIVE_PATH_AND_ACL_CAPABILITIES.md](NATIVE_PATH_AND_ACL_CAPABILITIES.md), [STATE_RECOVERY_AND_RETENTION.md](STATE_RECOVERY_AND_RETENTION.md), [PLACEMENT_CONTRACT.md](PLACEMENT_CONTRACT.md).

## 1. Boundary and prerequisite decisions

L1 independent operator acceptance remains open. This design does not advance L2 execution. Existing SQLite backups preserve application state, not source bytes or native source-file metadata. The fixed fictional recovery rehearsal proves a particular byte backup and observation-preserving move/inverse, not arbitrary restoration or preservation of effective rights.

Before implementing any source-content backup interface, obtain explicit maintainer agreement on all of the following: generated-only test scope; exact approved purpose and selected source revisions; permitted local persistence and separate private destination outside roots and application state; positive native read/create rights of the actual recovery principal; byte/count/time limits and free-space policy; retained metadata classes and platform-specific preservation requirements; retention authority and a distinct empty restore destination. No numerical limits or retention period are chosen by this document. No production, network filesystem, provider, untrusted concurrent filesystem or source mutation is included. No model or cloud transfer.

For a proposed first supported profile, consider regular single-link files on a trusted static local filesystem, with independently enforced read-only source access. Reject unsupported metadata, ambiguous identities, aliases, incomplete preservation, unknown rights and unsupported durability rather than silently degrading. This profile requires separate approval and native acceptance on Windows and Linux.

## 2. Candidate evidence model (design, not schema)

A read-only admission preview would bind exact source root identity, scope/scan/policy and selected file/revision identities; approved purpose, actor/principal and rights observations; the independent backup and restoration destination identities and capabilities; permitted metadata classes, limits and retention policy; and freshness/predecessor. A canonical digest identifies the exact reviewed preview, not a signature, rights grant or substitute for native checks. Recompute and recheck all bindings before authorized persistence and before any restore. A modified selection, policy, identity, capacity or destination invalidates approval; require fresh review.

The proposed completion evidence must distinguish incomplete, verified-backup and independently restored states. Record exact byte hashes and sizes, bounded manifest entries, necessary protected native metadata and native verification results, not raw content in logs. Metadata required to reconstruct a supported object must actually be recoverable in the private backup; security-observation digests alone cannot reconstruct ACLs. Hash agreement alone cannot establish provenance or authorization. Missing authenticated binding or trusted independent anchor prevents positive admission. No implicit approval replay, automatic cleanup or active-state replacement.

For an authorized backup, future implementation would use exclusively created private destinations, stable checked handles, a bounded stream, repeated source identity/revision/metadata checks, and independently reread verification before publishing any success record. On ambiguous interruption, incomplete publication or failed verification, mark the candidate unusable; do not overwrite or automatically delete it. Define native durable commit and directory-entry guarantees separately; process-crash tests do not establish power-loss safety.

Restoration would write only into a new isolated, explicitly approved destination; never the original source or an existing file. Revalidate backup integrity, authority and metadata capability before opening any output. Verify restored bytes and all required native metadata against independent expected evidence. Failure of any required class blocks acceptance; a verified restoration is not permission for L3.

## 3. Admission and restoration test design

All fixtures must be generated locally from known bytes and independently recorded metadata. Run the approved future implementation on native Windows and Linux. Platform-specific unsupported cases must return explicit blockers, not silently pass. The full native backup/restore test matrix has not been implemented or executed; the later L2a pure prerequisite assessment is separately recorded below.

| ID | Generated case / injected condition | Required result |
|---|---|---|
| L2-A01 | Single regular file; explicit exact approval; private new destinations; stable source and supported metadata | Positive candidate only after all native and policy checks; independently verify bytes and metadata, not just self-reported status. |
| L2-A02 | Missing purpose, read authority, persistence grant, retention policy or actual-principal evidence | Block before persistence; no output file or directory created by operation. |
| L2-A03 | Changed scan, policy denial, revision, selection, principal or destination binding after preview | Reject stale approval; no new write; require fresh exact preview. |
| L2-A04 | Source alias, hardlink, junction/reparse, symlink, foreign device, ambiguous same-device alias or path escape | Abstain; never traverse or retain unapproved bytes. |
| L2-A05 | Backup destination inside any source/state, synchronized or nonprivate destination, overlap with restore destination, alias or preexisting target | Reject unsupported or ambiguous destination; no overwrite. |
| L2-A06 | Native denial, changed security descriptor/ACL, unsupported streams/xattrs/metadata, incomplete effective-right evidence | Block; distinguish unsupported from denied. No positive grant from historical observations. |
| L2-A07 | Selected size/count exceeds explicit budget, insufficient space, timeout, arithmetic overflow or changed file size | Refuse or mark incomplete; never report verified success. |
| L2-B01 | Source revision/identity changes during a read or after opening handle | Stop and invalidate candidate; no usable manifest. Original source never modified by recovery code. |
| L2-B02 | Interrupted stream, short write, failed flush or process termination before completion | No usable verified record; preserve incomplete output privately for explicit maintenance decision. |
| L2-B03 | Fault between verified bytes, manifest publication and durable completion; restart with missing/ambiguous record | Independently reconcile; no automatic retry or positive claim; no cleanup by default. |
| L2-B04 | Modify/truncate/replace bytes, metadata, manifest, trusted binding or directory after completion | Reject verification/restore; detect corruption and invalid authority separately. |
| L2-R01 | Authorized restore from independently verified complete backup to a new isolated directory | Exact byte/size and required native metadata match; original source, application state and backup unchanged. |
| L2-R02 | Restore destination preexists or appears between preview and creation, ancestor identity changes, or destination is aliased | Block; preserve intervening files and do not overwrite. |
| L2-R03 | Native metadata restoration denied or unsupported (owner/group/mode/ACL or other required class) | No accepted restoration; report exact missing class without sensitive identifiers. |
| L2-R04 | Interrupt restore before bytes, metadata or final verification; repeat after restart | No accepted restoration or blind retry; preserve ambiguous outputs for human decision. |
| L2-R05 | Restored data matches hash but not required metadata or vice versa | Fail independent verification; no L3 admission. |
| L2-R06 | Attempt to restore to original source or activate a recovered SQLite database | Reject; neither operation is part of L2. |
| L2-T01 | Attempt automatic expiration/deletion, including last usable backup or legal-hold unknown | Reject; separate retention approval and dependency/recovery checks required. |
| L2-P01 | Inspect diagnostics, process arguments, network requests and logs on all success/failure paths | No raw source bytes, secrets, private ACL/principal identifiers or external traffic in logs or network. |

## 4. Native evidence and acceptance record

Linux: independently compare regular-file bytes, UID/GID, mode and access ACL when supported; explicitly classify other native metadata (timestamps, extended attributes, security labels, file flags, sparse layout and links) as required or unsupported before admission. Windows: independently compare bytes, owner/group/DACL and applicable file attributes/timestamps; classify SACL, integrity labels, alternate streams, EFS, compression and reparse/link semantics before admission. Do not equate POSIX mode or DACL observations with complete effective authorization. Do not grant privileges to make a failing test pass. Test actual native denied and changed metadata cases under non-elevated principals. Both platforms require a separately defined durability boundary.

Record exact commit, OS/filesystem, Python, actual principal class (not private identifiers), test IDs, observed outcome, failure injection point, manifest integrity, independent source-before/after and restored-byte/metadata verification, and omitted/unsupported classes. A test skipped because of unsupported native capabilities is not positive acceptance for that profile. Do not retain generated backup artifacts in CI by default. L2 completion needs independently witnessed successful isolated restoration within the agreed profile, with all mandatory negative cases passing and no source mutation. L3 still requires its own separate operation approval and executor rights, dependency, target and recovery evidence.

## 5. Next decision

First obtain the renewed L1 operator report. Then agree the exact generated-only recovery profile and persistence/retention/isolation boundary before implementation. This document deliberately adds no CLI, API, database table, dependency, write path or permission.

## Revision 2.27 scheduling clarification

The partial L1 report allows independent pure, non-mutating engineering to continue. L2a may implement only an internal deterministic hypothetical admission evaluator and synthetic tests: all outputs non-executable, no filesystem access, source bytes, persistence, CLI/API, authority or real admission. This is not a positive recovery result. L2b actual persistence, backup and restoration still require specific prior agreement on the profile and boundaries in section 1. L1 acceptance and L2/L3 safety gates remain open.

## L2a pure recovery prerequisite assessment

L2a internal pure assessment implemented in src/docrefactor/recovery_admission.py: 19 explicit hypothetical requirements and 12 reviewed/current binding fields, unknown/denied/unsupported/contradictory/malformed/stale states fail closed, stable sanitized blockers, executable always false. Six synthetic test methods enumerate missing and nonconfirmed evidence, binding changes and omissions, malformed values, extra fields, no disclosure and deterministic results. This is a prerequisite logic component, not evidence acquisition, positive native authorization, backup, recovery, executor or a public API. The actual generated-only profile, persistence/retention/isolation and native acceptance remain gated. Exact-head CI pending; no full local repository execution claimed.

PR #40 accepted at 8c3bd5cba434668c8b6d0f8d39f63eae654ba033 (CI 47826467258, 12/12; synthetic research 47826467140, 6/6), merged at 574084d553b6c023e13a37dafece814f4848f5e6. Browser job 146653978506 passed 21 tests; Linux 146653978700 and Windows 146653978927 logs confirm all six recovery admission tests passed. No independent full L1 acceptance or actual recovery.

## Historical outgoing reference coverage in preflight

L3a: expose the latest saved outgoing reference coverage category in the existing blocked preflight, distinguishing no observation, unsupported reference coverage, truncated limited Markdown, nontruncated limited Markdown and invalid stored coverage metadata. Keep historical edge counts, latest-only semantics, policy filtering and existing SQL/time/payload bounds. Invalid coverage evidence suppresses the item counts. Add localized explanation to the preflight table and explicit blocker codes for missing, unsupported or truncated reference evidence. Complete dependencies, live identities and every operation remain unverified/blocked. Tests extend the actual saved synthetic Markdown journey and cover saved non-Markdown observations and malformed coverage metadata. No schema, new API route, dependency, source-content read or write. Exact-head CI pending.

## L2b candidate recovery architecture and profile (design only)

Compare three alternatives before any runtime implementation:

| Alternative | Fit | Unresolved acceptance |
|---|---|---|
| Existing fixed synthetic rehearsal + Python standard library | Reuse existing checked-handle, exclusive creation, byte hash and restart concepts; no dependency added. | Byte copy and observation digests cannot reconstruct complete native security metadata; native metadata capture/restore, private storage and durability must be designed and verified separately. |
| Platform-specific native recovery adapter | Can be scoped to exact declared Linux and Windows metadata classes and fail closed at unsupported classes. | Requires platform-specific code, native rights and restoration tests, no elevation, validated path/handle semantics and independent durability evidence; higher maintenance burden. |
| External backup tool (Restic is already a candidate in FUTURE_SECURITY_CONTRACTS.md) | Evaluate separately as a potential repository/integrity backend, behind the same admission contract. | No tool/version/license or native ACL/stream restoration verified in this increment; no adoption, installation, network access or assumption of fit. Require exact release, license/dependency/provenance review, offline destination and independent restoration experiments before choosing. |

Proposed first experiment, not an authorized capability: generated single-link regular files only, trusted local filesystem, non-elevated principal, independently read-only source, two distinct new private directories outside source and state. No symlinks, junctions, hardlinks, network filesystems, cross-device aliases, unknown required metadata or concurrent external mutation. Prefer extending the checked-handle native approach for the initial experiment rather than adopting an unverified external dependency. The choice is provisional until native metadata preservation and restoration tests are feasible.

Proposed manifest envelope: format version, opaque exact scope/selection/approval binding, source identity/revision per entry, expected size and byte digest, protected recoverable native metadata representation and profile version, backup and restore destination bindings, resource limits, retention authority, per-entry verification results and completion state. Keep private metadata out of diagnostics. Require independent trusted binding and exclusive creation; a hash is not an authenticated approval. Incomplete manifests cannot authorize restoration; no overwrite, automated cleanup or active SQLite replacement. The manifest is a design, not an implemented schema or published format.

Acceptance sequence: (1) agree exact generated-only scope, metadata profile, limits, retention, private destination and native durability requirements; (2) establish read-only source and destination isolation independently; (3) run A01–A07 and negative native metadata cases; (4) verify B01–B04 across interruption and corruption boundaries; (5) restore into a separately authorized empty location and verify R01–R06 against independently captured bytes and native metadata; (6) check T01/P01, no source changes, no actual user bytes in CI. Neither the generated-only experiment nor any numeric limits, persistence/retention authority or actual backup implementation is approved by this design. L1 acceptance remains open. Continue independent read-only work without repeatedly requesting decisions.

## Recovery proposal and preflight readiness

U2/L3a: expose the existing blocked preflight's six global unverified conditions and selected logical bytes in a localized summary, followed by every per-operation blocker already returned by the service. No new probes, permissions or source reads; reject unexpected positive global flags or invalid per-operation blocker arrays rather than displaying a misleading result. The selected logical bytes are historical, not storage capacity or backup size. The proposed L2 generated-only experiment is documented separately with explicit limits, private retention, platform metadata and acceptance sequence; not approved or implemented. Exact-head CI pending.

See [L2_GENERATED_RECOVERY_PROPOSAL.md](L2_GENERATED_RECOVERY_PROPOSAL.md).

## L2b generated-only manifest and native prerequisite observations

The maintainer explicitly approved the generated-only L2b proposal on 2026-12-07, including its scope, numerical limits, isolated private persistence and test-lifetime retention. This does not approve any real documents, source mutation, general CLI/API backup, L3 or release. PR #52 integrated at `4ee22ef00b7b9a24162486b5da01e3edb69b6f7c` after exact-head CI 47855860081 (12/12) and synthetic research 47855860034 (6/6); browser 146756510567 passed 21/21.

First L2b increment: `generated_recovery.py` binds the approved count/size/depth/time limits, portable nonambiguous relative paths, independent expected fixture byte digests, source revision digests, exact opaque context and destination bindings to an immutable canonical manifest. Recompute the manifest for exact review binding; this is not authenticated authority. Linux checks actual pre-opened descriptors for regular single-link source, read-only handle and mount, revision, sparse/layout and additional xattr observations; private parent identity, native process create-access observation and absent fixed child. No source bytes read, no new output or persisted manifest, no API/CLI, no external traffic or dependencies. Native path provenance, disjointness, source mount setup, ACL reconstruction, file flags, capacity, durable publication and Windows native evidence remain open. Linux and Windows core tests exercise limits, changed bindings and explicit platform abstention; the Linux-specific cases use synthetic writable temporary directories and deliberately cannot positively admit them. No positive native acceptance or recovery success is claimed. Exact-head CI pending.

Next: complete independently enforced generated-only source and destination scope/identity checks, bounded native metadata/rights/capacity observations and a non-elevated native experiment harness. Then implement exclusive backup streaming, durable incomplete/verified state and separately confirmed isolated restore per L2 acceptance design. No additional maintainer scope approval is needed for this specific approved profile; all native evidence and L1 gates still apply.

## L2b fixed generated workspace scope

PR #53 accepted at `3f1385a885be70bc9fbc03db61dda62ce3a21651` (CI 47857727933, 12/12; research 47857727808, 6/6), merged at `9302d7a2afe3a9d4997ac37b213bf52abe7fdc9d`. Linux job 146763157136 passed all six new tests; Windows 146763157126 passed four and explicitly skipped two Linux descriptor tests. Native Windows acceptance remains open.

Second L2b increment: internal `generated_recovery_scope.py` checks a fixed disposable workspace descriptor, exact source and parent bindings, absent backup/restore children, absent state child, and descriptor-relative no-follow path traversal. Linux procfs mount IDs detect nested mounts including same-device bind mounts; O_PATH pins regular single-link files before reopening the verified handle. No byte reads or writes. A conservative preliminary two-copy capacity/inode observation includes per-file allocation rounding and 1 MiB per-copy metadata allowance; it is not a reservation, quota guarantee or proof of durability. Scope provenance, external aliases, native metadata reconstruction, read-only mount setup, actual capacity reservation, Windows evidence and native durable publication remain blockers. Four additional synthetic regressions; exact-head CI pending. No new dependencies or workflows.

Next: implement native metadata representation and independently generated read-only mount/private destination harness, including explicit unsupported metadata refusal. Then integrate the exclusive backup stream and verified completion only behind actual admission, followed by isolated restore. The approved experiment remains the only persistence scope.

## L2b Linux reconstructable metadata observation

PR #54 accepted at `885b029a12d154ea0b9189792168254bef7888bd` (CI 47860186333, 12/12; research 47860186201, 6/6), merged at `669bef3d9f2f17711ae0f6b57d678d6f267b563a`. Linux 146771867466 passed all four new tests; Windows 146771867041 passed two and skipped two Linux-only tests. No positive native recovery acceptance.

Third L2b increment: immutable private Linux metadata record includes UID/GID, ordinary permission mode, nanosecond mtime and exact bounded POSIX access ACL xattr or explicitly observed absence. Validate ACL encoding, tag ordering, named identity uniqueness, permission masks and mode agreement; reject extra xattrs, special permission bits, sparse allocation observations, unsupported timestamps and semantic file flags. Native descriptor observations bracket repeated ACL/flag/stat checks, and refuse unsupported architecture/ioctl instead of inferring success. The workspace observation includes sanitized metadata blockers, not private IDs or ACL bytes. Five synthetic regression methods, including actual native ACL fixture where supported and injected failure paths; platform/volume skips are not acceptance. No metadata restoration, file content reads, persisted manifest, destination writes, dependency or workflow added. Exact-head CI pending.

Metadata classes for this restricted Linux profile: mtime at exact observed nanoseconds is required, with native destination roundtrip still to prove; atime is observation-only and excluded from restoration (source is independently read-only); ctime and birthtime are not restorable and excluded, with ctime still used for revision checks. Directory ownership/mode/ACL inheritance are isolation prerequisites rather than preserved source-tree metadata: use newly created private directories with verified absence of default ACL and reject inherited or unsupported output metadata. File access ACL is required including absence, but setting and verifying it without elevation remains to implement. File allocation representation EXTENTS is not a semantic metadata flag; other flags are refused. Native filesystem support, actual sparse detection, privilege restrictions, timestamp reconstruction, read-only mount setup, external aliases, capacity reservation, Windows metadata, backup and restoration are still unaccepted.

Next: independently generated non-elevated experiment harness with read-only mount, exact trusted fixture binding and safe destination creation; then exclusive backup streaming and independently verified private metadata publication. Continue the Windows-specific native contract separately. No production authorization.

## First Linux vertical slice (CI pending)

PR #56 feasibility passed (job 146783036003). The fixed generated-only roundtrip in scripts/generated_recovery_roundtrip.py exercises actual source-byte backup, distinct restore with independent metadata comparison, wrong approval, existing target, changed backup bytes and interruption before completion. It is not complete L2 acceptance: full multi-file limits, native Windows, remaining A/B/R/T/P cases, general principal/isolation and power-loss boundaries remain open. See DEVELOPMENT_STATUS for exact-head evidence.

PR #57 native fixed Linux roundtrip passed CI 47864457270, job 146786905822. Windows native feasibility witness prepared; full Windows SACL/integrity and read-only source contract, multi-file limits and remaining matrix still open. See DEVELOPMENT_STATUS for exact evidence and limitations.

PR #58 Windows feasibility passed CI 47867510543, job 146797722896. Fixed Windows backup/restore and representative refusals prepared in scripts/generated_recovery_windows_roundtrip.py; exact-head CI pending. Full capacity reservation, directory/source isolation, SACL/integrity, durability and multi-file/fault-matrix acceptance remain open.

PR #59 fixed Windows roundtrip passed CI 47868721585, job 146801996214. The shared record binding and Linux multi-file/source-unavailable restore plus actual backup and restore interruption increment is pending CI. Windows multi-file, capacity, isolation, SACL/integrity and durability remain open; see DEVELOPMENT_STATUS.

PR #60 Linux multi-file source-unavailable restore and interruption of both phases passed CI 47870639018 (job 146808821457). Windows corresponding multi-file experiment, protected source directories, allocation observation and shared manifest reconstruction prepared; exact-head CI pending. Full limits, native isolation/metadata/durability and acceptance matrix remain open.

PR #61 Windows four-file source-independent restore, allocation and both interruption phases passed CI 47872824855 (job 146816579940). Exact-boundary native recovery and extra xattr/alternate-stream refusals prepared; exact-head CI pending. SACL/integrity, full isolation and durability, remaining A/B/R/T/P cases and independent L1 acceptance remain open. No broader authority.

PR #62 passed exact-head CI 47874283168 (12/12) and research 47874283197 (6/6), merged at `f0015bf529b8147afed685179b6ea906ac6a7a93`. Native Linux 146821701426 and Windows 146821701185 both exercised source-unavailable recovery of 32 files, 64 MiB total, 16 MiB per file, eight-component paths, and refused unsupported Linux xattr / Windows alternate stream. This is native boundary evidence, not full L2 acceptance.

Completion-publication interruption and Windows label/SACL-access observation prepared; exact-head CI pending. No full SACL absence, privilege elevation or power-loss evidence. Missing external completion anchor remains blocking even if the final completion filename exists. See DEVELOPMENT_STATUS for evidence. Full L2 and independent L1 acceptance remain open.

## Current engineering evidence and residual gates (after PR #65)

PR #65 accepted at `992ac666cf5518b08936fcdeab4ff736ed42adea` (CI 47880429219, 12/12), merged at `3026b0e0ccb418af27af66ad0bfff5810fde17da`. Linux job 146843367011 and Windows job 146843366814 explicitly verified six targeted stream faults each (partial write, injected flush failure and expired cooperative deadline in backup and restore). Retained incomplete state, no publication and refusal of blind retry; no hardware fault or power-loss claim.

This ledger classifies evidence, not phase acceptance. The fixed CI-only generated profile has actual source-byte backup and source-independent restoration at its exact approved numerical limits on both OS (PRs #57–62). PR #63 adds publication interruptions and restricted Windows security observation; PR #64 adds identity, privacy and conflict refusal; PR #65 adds stream failure cases. Every row below remains subject to the complete acceptance design and independent native evidence. Partial evidence never promotes a row to accepted.

| ID | Verified generated evidence | Residual blocking evidence |
|---|---|---|
| A01 | Native fixed and 32-file/64-MiB roundtrips, independent expected bytes/metadata | Full required metadata including Windows SACL/integrity and independently enforced scope/rights |
| A02 | Fixed scope/retention, exact digest checks, pure admission evaluator | Independent operational purpose, grant, retention and principal authority; no generic writer |
| A03 | Wrong digests, Linux stale review, pure binding cases | Native changed Windows revision and all relevant policy/identity bindings |
| A04 | Linux hardlink/symlink, Windows hardlink, native handle/mount/reparse checks | Remaining native reparse, cross-device, same-device external alias evidence |
| A05 | Exclusive fixed target, protected DACL/mode, absence checks | Independent destination provenance, disjointness and effective rights for full profile |
| A06 | Linux xattr, Windows ADS and DACL refusal; native flags/layout and metadata checks | Full SACL/integrity, unsupported native attributes and effective rights matrix |
| A07 | Exact maximum limits, pure overflow cases, native allocation, injected deadline | Actual capacity denial and external watchdog kill/reap evidence |
| B01 | Repeated source identity/revision and bytes checks; stale review | Controlled source-change-during-stream evidence or proof that isolation excludes it |
| B02 | Actual process exits and native partial-write/injected flush failures | Remaining specific native failure boundaries and reconciliation |
| B03 | Actual before/after publication interruptions; missing external anchor refuses | Defined durable commit/reconciliation guarantees, including ancestor namespace and storage limits |
| B04 | Modified data, manifest, mode/DACL, invalid anchor refusals | Remaining replacement/alias and native metadata cases |
| R01 | Isolated source-independent multi-file restore and exact independent checks | All required native metadata, authority and verified isolation |
| R02 | Preexisting/intervening destination preserved | Remaining ancestor identity, alias and concurrent creation evidence |
| R03 | Reconstructable supported Linux metadata and observed Windows descriptor/timestamps | Explicit metadata reconstruction denial and unsupported-class handling |
| R04 | Abrupt exits and targeted stream faults during restore, no blind retry | Remaining publication/metadata fault boundaries |
| R05 | Independent byte and native metadata comparison | Independent mismatched-metadata failure and complete metadata coverage |
| R06 | Fixed distinct restore only; no original/state writer | Native alias and prohibited destination coverage |
| T01 | Private incomplete outputs retained; no cleanup API | Actual retention authority and independent disposal/absence-of-automatic-deletion evidence |
| P01 | Sanitized fixed categories, no artifact upload or product network dispatch | Independent diagnostic/argument/egress inspection across all paths |

**Critical path:** do not expand the recovery engine or create a PR for every residual predicate. Resolve the specific Windows full-SACL verification decision without elevating the recovery worker; then consolidate the remaining native isolation/authority, metadata failure, capacity/watchdog and durability/reconciliation evidence into a coherent acceptance increment. If the agreed native profile cannot verify a required class, keep it blocked; no positive admission by omission. A trusted controller's fixture creation does not itself prove full SACL absence. Process exits and flush calls do not prove power-loss safety.

Independent L1 operator acceptance and separately approved L3 copy operation remain prerequisites. While native acceptance is blocked, advance P5 installed-preview evidence and P1/P4 independently where authorized; no new model, real data, release or source operation. See the active plan and DEVELOPMENT_STATUS for exact-head evidence.

### Consolidated round 1 closure increment (pending exact-head CI)

The existing ledger remains authoritative; this increment targets A03, A07, B02 and R03/R04 together rather than declaring acceptance one predicate at a time. Native stale Windows root replacement, actual bounded-volume Linux backup/restore capacity refusal, external watchdog kill/reap on both OS and injected restore timestamp reconstruction failure are implemented but not yet verified. Restoration rechecks native free capacity; Linux checks physical allocation accounting of the retained reservation, not a guarantee against external consumption. The fixed ext4 images are 16 MiB each, retained after unmount, with ballast confined to their generated volume; only the existing test controller mounts the image. Windows actual low-capacity native witness remains unavailable, not passed by the Linux result. The full required SACL/integrity, authority/isolation and remaining reconciliation/metadata evidence still gate acceptance. No claim of power-loss safety, real-workspace authorization or independent human acceptance. See DEVELOPMENT_STATUS for implementation-selection reasoning and exact evidence.

### Independent full-SACL read-only exception and current evidence

PR #69 accepted at `45825da6f36565528b2b669939cadb42c181958a` (CI 47895380043, 12/12), merged at `a1cf4112efb73b5bf93df0c70642e1ebf61d56e5`. Linux job 146896396844 verified both external watchdog terminations/reaping, both actual isolated 16 MiB ext4 capacity refusals, injected timestamp denial and boundary recovery. Windows job 146896396934 verified stale replacement-source refusal, external watchdog backup/restore, injected timestamp failure and boundary recovery. No complete L2 acceptance.

On 2026-12-07 the maintainer explicitly accepted the consolidated two-part authorization: (1) independent privileged SACL verification, exclusively read-only on the fixed generated test files; (2) one narrowly supported reversible operation on a synthetic replica after independent L1 and L2 acceptance, without overwrite or real documents. This is not authority for the recovery worker to enable privileges, set SACLs, inspect real files, perform a general source write, activate recovered state or release the product. The second authorization is conditional; implementation/execution of the new L3 operation remains gated.

The controller-only test verifier uses a temporarily enabled existing privilege for the minimum native security handle, restores the exact prior token privilege state, reads the full descriptor using BACKUP_SECURITY_INFORMATION, rejects any nonempty SACL and explicit integrity label, and compares absent/null/empty SACL state and applicable flags against the known source, reobserved source and independent restored files. No raw descriptor logging or SACL setting. Native exact-head CI pending; unavailable privilege/descriptor or any mismatch blocks the evidence. This does not close A01/A06/R01/R03/R05 for the general product, establish required directory metadata/rights, prove Windows low capacity denial or replace independent L1. P3 authorization is conditional on both accepted gates; no real source operations.

### Full-descriptor evidence and consolidated capacity/reconciliation increment

PR #70 accepted at `56d6c33053b3b66d2f91eeff0d5f42e55bf5fd5f` (CI 47898173849, 12/12), merged at `ad647b8a517ed6204e311e043ef81b3f6835c801`. Windows job 146906287675 independently observed the full descriptor and exact absent/null/empty SACL state on the 4-file and 32-file source/restored fixtures; restricted worker full-SACL access remained denied. GetKernelObjectSecurity with BACKUP_SECURITY_INFORMATION succeeded on the minimal security handle after the controller's previous privilege state was restored. The fixtures had no nonempty SACL; this is not a native negative nonempty-SACL witness, nor general product admission.

Next consolidated increment: actual Windows capacity denial using two newly created fixed 64 MiB NTFS VHD files in the disposable CI environment. Existing trusted controller authority only: diskpart creates the bounded image file, Mount-DiskImage/Get-DiskImage identifies the one newly attached RAW non-system/nonboot disk, initialize and format only its verified new partition object. Never select/format a host disk, never fill the runner disk. Scope to the fresh private fixture directory on the bounded labeled NTFS volume, allocate bounded private ballast with actual native allocation, and require the specific capacity refusal (exit 78) from the unchanged restricted worker's real backup/restore preflight. Independently check no destination was created and retained backup remains valid. Dismount only the generated image and retain it. If the hosted environment cannot mount it, fail closed. No new privilege assignment, dependency, runner job, upload or real data. Linux publication uses same-directory renameat2 RENAME_NOREPLACE after exclusive staging, file and directory fsync, with process termination before/after final publication and missing anchor refusal. Both platforms independently verify exact restored tree, completion record and native metadata after the worker finishes; Windows checks restored private directory DACLs and completion record stream profile. These are bounded process/namespace reconciliation observations, not power-loss proof. Exact-head CI pending, no local execution of native tests. References: https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-server-2012-r2-and-2012/gg252579(v=ws.11) ; https://learn.microsoft.com/en-us/powershell/module/storage/get-diskimage ; https://learn.microsoft.com/en-us/powershell/module/storage/format-volume .

A07/B03/R05 progress does not close the matrix: independent L1, all authority/isolation and unsupported metadata cases, remaining native durability boundaries and final acceptance remain gated. No L3 execution until the agreed prerequisites pass.

### PR #71 verified capacity and publication; grouped residual evidence

PR #71 exact head `682dbccfb346af852d3c20de8416e8c68547e7cf` passed CI 47913531407 (12/12), squash-merged at `5f3696686dda10370c839532f3e9cd24f7191d59`; post-integration CI 47915382480 succeeded. Windows job 146957105544 witnessed both native capacity refusals on separately bounded 64 MiB NTFS VHDs, and Linux job 146957105716 witnessed both native capacity refusals, actual interruption before/after exclusive staged publication and independent restored tree/record/metadata checks. Both native boundary roundtrips passed. Startup failure 47900032706 had no jobs; 47910467378 and 47912817768 failed only the Windows capacity-controller step; final interpreter resolution and fresh-volume path handling passed. No power-loss, production admission or L1 acceptance claim.

This increment adds a Linux write-open probe on the mounted read-only fixture (no write or truncation), independent metadata-mismatch refusals with unchanged generated restored bytes on both OS, and refusal when a synthetic state marker appears before restoration, preserving that marker. Exact-head CI is pending; no local native execution claimed. No source mutation, privilege grant, SACL setting, new dependency or public writer. Remaining unsupported metadata/alias/effective-right evidence and independent L1 still gate L3.
