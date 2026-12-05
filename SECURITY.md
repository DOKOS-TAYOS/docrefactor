# Security and privacy

Development preview. Do not process real company documents, run against live or hostile trees, or expose the workspace publicly. Use a static, read-only synthetic/copy tree with OS-level read-only permissions and trusted local workspace permissions. Path guards are defense in depth, not a TOCTOU-proof sandbox. Bind mounts, aliases and network filesystem semantics are not fully detectable. No ACL observation or privacy clearance is performed. Metadata itself can be sensitive; SQLite stores relative paths and file metadata locally. Restrict access, retention and backups. Never commit state or raw logs.

There is no outbound inference client, cloud provider, model inference or source mutation API in this increment. Later cloud access must be denied by default, purpose/revision/provider/representation-specific, policy-enforced and budgeted. Unknown, incomplete and restricted data must not be sent. Model suggestions are never approvals. Later writes require isolated execution, explicit revision approval, verified recovery, conditional preconditions and durable journal. No permanent deletion in the initial product.

Report suspected vulnerabilities privately to the repository maintainer; do not attach real data or credentials to public issues.

The explicit duplicate audit reads bounded file bytes only from the current scan scope and never writes to the source. It checks observed directory/file identity and revision around reads. It cannot certify hostile concurrent filesystems or undetectable changes and does not grant deletion eligibility. Keep reports containing relative paths private.

The optional local web interface binds only to 127.0.0.1; do not proxy or expose it. It is not enterprise authentication. Session cookies are HttpOnly/SameSite Strict and not Secure because HTTP loopback is the only supported transport. Use an isolated trusted workstation, strong token and private workspace. Origin/host, CSRF, body limits and login throttling are defense in depth; browser and dependency security review remain required. Do not configure external telemetry exporters or reuse a shared process with untrusted instrumentation.

Managed denials are local append-only approvals, not grants; the browser displays and confirms an exact preview digest. Scoped database reads hold a policy-revision snapshot and stale revision writers are rejected. Only the single local operator is supported; already displayed information cannot be retroactively revoked. Stop the application before manual TOML edits and preserve the private state database, which contains authoritative managed rules.

Native permission observations may expose sensitive owner/group identifiers and ACLs. The explicit local operation uses existing permissions without elevation; it does not inspect read-denied paths or confer permission to read, share or remove files. No share-level, SACL, group expansion or effective access decision is implemented.

Preliminary text analysis is explicitly selected, bounded to 1 MiB, and uses a separate trusted Python parser process with a deadline. Process separation is not an OS sandbox and does not authorize complex untrusted formats. No content/secret values or raw external reference targets are returned; heuristic counts never clear sensitivity, egress or removal. No links are opened or fetched.
