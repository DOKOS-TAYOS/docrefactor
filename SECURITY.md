# Security and privacy

Development preview. Do not process real company documents, run against live or hostile trees, or expose the workspace publicly. Use a static, read-only synthetic/copy tree with OS-level read-only permissions and trusted local workspace permissions. Path guards are defense in depth, not a TOCTOU-proof sandbox. Bind mounts, aliases and network filesystem semantics are not fully detectable. No ACL observation or privacy clearance is performed. Metadata itself can be sensitive; SQLite stores relative paths and file metadata locally. Restrict access, retention and backups. Never commit state or raw logs.

There is no network client, cloud provider, inference or source mutation API in this increment. Later cloud access must be denied by default, purpose/revision/provider/representation-specific, policy-enforced and budgeted. Unknown, incomplete and restricted data must not be sent. Model suggestions are never approvals. Later writes require isolated execution, explicit revision approval, verified recovery, conditional preconditions and durable journal. No permanent deletion in the initial product.

Report suspected vulnerabilities privately to the repository maintainer; do not attach real data or credentials to public issues.
