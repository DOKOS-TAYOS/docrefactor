# Development rules

Use English for code, comments, commits and technical docs. Keep source audit read-only; no paid services, real data or cloud transfer in tests. Never add write or egress capability without the corresponding deterministic approval, scope, isolation and recovery contracts. Keep runtime dependencies minimal and review licensing before adding any. Run the synthetic tests and CLI smoke on Windows and Linux; do not claim unverified results. Update README and docs/DEVELOPMENT_STATUS.md and acceptance evidence per increment. Preserve repository protections and require current-head CI before integration.

For resumed development, start with `docs/DEVELOPMENT_PLAN.md` (current delivery order and next bounded milestone), then `docs/DEVELOPMENT_STATUS.md` and the applicable specification/security contracts. Refresh remote HEAD and CI; the plan is not merge or deployment authorization.
