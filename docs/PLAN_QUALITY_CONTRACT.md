# V2-D1 historical plan quality presentation

The existing saved blocked plan and explicit read-only preflight remain the only
source of inspection data. D1 adds an operation-level review priority
partition in the authenticated browser. It consumes no additional source or
database query and does not change plan or inspection digests.

Bind the inspection operations one-to-one to the selected saved draft
item IDs and exact source/target paths, excluding excluded candidates. Reject
duplicates, unexpected paths, inconsistent counts or invalid dependency states
rather than presenting misleading aggregate results. The existing active
scope/root/scan/revision checks and edit/reload invalidation remain in force.

Count each operation once, in priority order:

1. At least one observed historical incoming or outgoing relative relation
   change.
2. At least one unresolved outgoing edge, with no observed change.
3. Impact unavailable, limited by work bounds, not evaluated, missing,
   truncated or non-evaluated outgoing reference coverage, with no preceding
   positive finding.
4. No relation change or unresolved outgoing edge observed in the limited
   available historical reference evidence.

These are disjoint operation counts, not edge counts, scores, safety ratings,
or a claim about all document dependencies. A reference can appear at both
endpoints, so summing directional edge counts across operations would not
count unique edges. Group 4 does not prove dependency absence or clearance.
All operations remain blocked, even if the group has zero known changes.
The existing per-item details, path occupancy graph and unverified
identity/rights/storage/recovery/dry-run conditions remain visible.

This is presentation-only; no recommendation to execute, new operation
profile, automatic exclusion, native code identity or permission change.
English and Spanish labels. Existing browser fixtures plus artificial
inspection wire cases exercise the partition and priority order. Artificial
wire cases are not measured reference observations. Exact-head CI required;
no independent usability evaluation yet.
