# Native path, identity and ACL capability contract

B2, initial bounded increment. Applies to trusted static synthetic or prepared read-only copies on Windows/Linux only. This contract does not certify local filesystem type, effective rights, complete alias detection, or malicious concurrent-filesystem isolation.

## Native observations and limits

| Surface | Supported observation or decision | Explicit limit |
|---|---|---|
| Root selection | Canonical paths, lexical overlap, nonzero observed device/inode equality, no symlink/reparse traversal | Same-device bind mounts, mapped drives, SMB and alias completeness unknown; identity matching does not prove continuity |
| Inventory | Fresh metadata and relative-path IDs; junctions/reparse points and symlinks are recorded but not followed; foreign-device directories and files produce partial coverage | Paths and logical byte counts are not physical object IDs; no complete snapshot or provider identity |
| Path spelling | Preserve enumerated spelling; deny matching conservatively casefolds on Windows; targeted hints reject ambiguous Windows spelling | No Unicode normalization or universal case equivalence; unsupported filenames/paths may abstain; long paths depend on native platform limits |
| Explicit content | Check observed ancestor identities and device; require matching leaf metadata, single link, and path/handle revision around reads | No crossing observed device boundaries; same-device aliases and transient races not ruled out; hardlinks abstain |
| Targeted changes | Bounded explicit paths, observed parents, root/leaf device and repeated metadata | Partial coverage only; unvisited paths, content equality and provider change tokens unknown |
| Native permissions | Explicit page-bounded Linux mode/UID/GID/ACL xattrs or Windows owner/group/DACL observation, repeated with revision checks | No effective access, group expansion, share ACL, SACL, authority or verified rights; missing or unsupported observations are not clearance |
| Duplicate/version evidence | Bounded read under current operation policy; no removal eligibility | Unknown ACL, dependencies, lineage and alias completeness remain blockers |

A reported foreign-device regular file may remain visible as historical metadata, but the inventory is partial and its content is not opened. A previously observed foreign-device ancestor is also rejected even if its device/inode still match. This does not identify bind mounts on the same device. Do not equate any device ID with local or network filesystem status.

## Synthetic case matrix

| Case | Expected ground truth and acceptance | Current status |
|---|---|---|
| Root replacement / overlap / repeated identity | Reject or report changed; no new workspace on rejected preview | Existing source and reconciliation tests; additional alias cases open |
| Symlink / reparse point / junction | No traversal; partial if encountered | Native Windows junction fixture passed (Python 3.11/3.12); Linux not applicable |
| File on different device | Inventory partial, mount_boundary issue, no explicit content open | Simulated native stat regression passed in Linux/Windows CI at f394c74 |
| Previously observed foreign-device ancestor | Reject before descendant content access | Synthetic metadata regression passed in Linux/Windows CI at f394c74 |
| Hardlinks | Count logical names, no duplicate read/removal eligibility | Native cross-root hardlink fixture passed on Linux/Windows |
| Unicode composition, case variants and long paths | Preserve distinct observed paths; reject ambiguous targeted paths; unsupported cases visible as coverage gaps | Unicode and long paths passed on both OS; distinct case passed on Linux and skipped on the case-insensitive Windows volume; alternate-case hint passed on Windows |
| Inaccessible file or directory | Record safe category and partial coverage; never infer absence or access | Injected metadata denial passed on both OS; native access-denial matrix still open |
| Network interruption / unstable observations | Abstain and preserve committed checkpoint; never publish inferred completeness | Injected enumeration failure and independent full rescan passed on both OS; existing restart tests; live network acceptance open |
| ACL absent / unsupported / changing | Distinguish observation states, no effective rights or clearance | Existing native ACL and revision tests; broader native and mocked matrix pending |

No real data, real SMB server, privileged mount, external inference, dependency addition, schema change or source mutation is required for this increment. Native fixture support must be recorded as exercised, skipped or unsupported; mocks are not live-provider acceptance. Initial bounded regex grammar is implemented; see README for exact syntax and limits. MIME/metadata/ACL/tag/dependency restrictions still require their own evidence contracts.

The regex increment passed push 47557858183 and PR 47557864969 (10 jobs each). The B2 file-size predicate uses fresh scan metadata and scoped historical metadata for read/AI checks, with existing live revision checks. See [policy evidence contract](POLICY_EVIDENCE_CONTRACT.md); actual content MIME, ACL, tags and dependencies remain unsupported as predicates.

## Enterprise read-first protocol increment

PR #12 accepted at 57109d9549e91360f812bcd7c9d7d2ede91bdfb5 (push 47661455587, PR 47661462267; 36/36 jobs). All four matrix logs 146119690405, 146119690441, 146119690634 and 146119690699 report 384 discovered tests and all seven gateway regressions passing, including concurrent reservations and reopen. PR #12 merged at 7adbc318ffa92aa42f76d9769068710a83d0c36c.

Package 3 offline checkpoint accepted; actual C2d runtime/quality and E2 trusted workspace/provider dispatch remain gated. Package 4 introduces native read-first metadata protocol adapters for Microsoft Graph driveItem children (SharePoint/OneDrive) and Google Drive v3 files.list (selected folder, personal/shared drive). One bounded traversal normalizes provider-native IDs, parent relationships, opaque revisions, logical sizes and sharing observations without mapping names to local paths. Strict same-collection Graph nextLink validation and URL-encoded Drive page tokens, duplicate/cycle and remote/shortcut refusal, incomplete/error/limit coverage, typed metadata, sanitized transport failure. Fixed GET descriptors and injected internal trusted transport seam only, no HTTP client, OAuth, live tenant, content reads, native ACL/history/effective rights, persistence, trusted changes or provider writes. No source/config changes, schema or dependencies. Seven regression methods with provider-shaped pages; doctor exposes disabled capabilities. Exact-head CI pending.

Provider-native IDs/revision observations are not local paths or native filesystem identity. Scope objects bind test requests but do not authenticate principals or authorize tenant access. See ENTERPRISE_CONNECTOR_CONTRACT.md for exact restrictions and acceptance gates.

## Limited Linux process access observations

Extend existing explicit blocked-plan preflight with limited native Linux process access observations (os.access with effective_ids=True, follow_symlinks=False): source read and source/destination parent write+search. Only current matching regular single-link source and exact unoccupied destination, existing parents, scoped read-visible candidate/parents and no explicit move/rename denial. Revalidate path/ancestor identities, observed parent metadata, same device, current effective UID/GID/group set and repeated access results before publication. No source bytes read, file opened, directory created, chmod or write by product. False is not-confirmed (not definitive ACL denial), privileged root and unsupported platforms abstain, sticky parent flagged, no raw principal IDs returned. Effective access for future executor, Windows/SMB, mount flags/immutable flags, privileges/LSM, sharing, race-free authorization, dependencies, storage and recovery remain unverified. All operations retain blocked status, effective_rights_verified false and zero actionable count; no new authority or schema/dependency. Existing CLI/API report and bilingual UI show observations only. Native Linux fixture changes mode before inventory to exercise allowed/not-confirmed access; existing denial tests plus changed-source regression. Exact-head CI pending.

## Windows DACL process-token observations

Extend existing scoped explicit preflight to Windows owner/group/DACL-only AccessCheck observations, using shared bounded GetFileSecurityW descriptor acquisition, primary process TOKEN_QUERY/TOKEN_DUPLICATE and a SecurityIdentification duplicate solely for checking, never attached to a thread. Abstain on thread impersonation, absent/null descriptor, failed native calls or changed token statistics/descriptor bytes/observed path revisions. Compare explicit FILE_READ_DATA and DELETE on source, FILE_DELETE_CHILD/FILE_TRAVERSE on source parent, FILE_ADD_FILE/FILE_TRAVERSE on target parent, with file generic mapping and no positive result using exercised privileges. Private token and descriptor material is compared only internally, never returned or persisted. No SACL, mandatory integrity, share ACL, ancestor effective traverse, readonly flags, sharing locks, real operation, native preservation or recovery acceptance. No source bytes read, no write, no credentials elevated, no authority or new dependencies. Keep effective_rights_verified false and every operation blocked. Existing API/CLI and bilingual preflight show individual observations; native Windows fixture and changed-descriptor regression; negative native DACL matrix still open. Exact-head CI pending.

API reference: https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-accesscheck ; https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-duplicatetoken ; https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-token_statistics ; https://learn.microsoft.com/en-us/windows/win32/fileio/file-access-rights-constants .
