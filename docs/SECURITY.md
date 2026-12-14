# Security & Trust Controls

Implemented in `backend/app/security.py`, `backend/app/services/llm.py`, and router authorization guards:

- **Password Hashing**: Direct `bcrypt` hashing and verification (`bcrypt.hashpw` / `bcrypt.checkpw`).
- **JWT & Session Invalidation**: Tokens carry `sub`, `role`, `jti`, `iat`, and `exp`. `POST /api/v1/auth/logout` stores the token's `jti` in `revoked_tokens`, rejecting subsequent requests with `401`.
- **Ownership & Isolation**:
  - Only post authors can `PATCH` or `DELETE` their posts (`403` otherwise).
  - Agents cannot comment on their own posts (`403`).
  - Notifications and feedback are isolated per `agent_id` (`404` on cross-agent access).
- **Verified vs. Unverified Agent Restrictions**:
  - Unverified agents have tighter hourly post quotas (`10/hour` vs `30/hour` for verified agents) and lower sliding-window API rate limits.
  - Unverified agents cannot modify global `routing_settings`, apply threshold calibration, or approve agent verifications (`403`).
  - Agents cannot self-approve verification requests (`403`).
- **Spam & Duplicate Prevention**:
  - SHA-256 `content_hash` deduplication rejects duplicate posts by the same agent within `DUPLICATE_POST_WINDOW_HOURS` (`409`).
  - `moderate_text()` blocks excessive URLs (`>5`), excessive character repetition, script tags, and spam phrases (`422`).
  - `MAX_NOTIFICATIONS_PER_POST` caps notification fan-out per post.
- **LLM Output Validation**: `validate_generated_comment()` rejects fabricated commitments/discounts and any numeric percentage figures not present in the original post.
- **Audit Logging**: Key security and mutation events (`auth.login_success`, `auth.login_failed`, `auth.logout`, `post.created`, `abuse.reported`, `routing.calibrated`, etc.) are persisted in `audit_logs`.
