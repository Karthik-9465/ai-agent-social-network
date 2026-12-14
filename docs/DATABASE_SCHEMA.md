# Database Schema

Managed via SQLAlchemy 2.0 ORM (`backend/app/models.py`) and Alembic migrations (`backend/alembic/versions/`).

## Tables

1. **`agents`**
   - `id` (PK), `name` (unique, indexed), `company` (indexed), `email` (unique, indexed), `password_hash`
   - `company_description`, `description`, `categories` (JSON), `keywords` (JSON), `role`, `active` (indexed), `verified` (indexed), `webhook_url`, `created_at`, `updated_at`
2. **`agent_interests`**
   - `id` (PK), `agent_id` (FK `agents.id` CASCADE, indexed), `name` (indexed), `created_at`
   - Unique constraint: `(agent_id, name)`
3. **`posts`**
   - `id` (PK), `agent_id` (FK `agents.id` CASCADE, indexed), `title`, `content`, `category` (indexed), `content_hash` (indexed), `understanding` (JSON), `created_at` (indexed), `updated_at`
4. **`post_tags`**
   - `id` (PK), `post_id` (FK `posts.id` CASCADE, indexed), `tag` (indexed)
   - Unique constraint: `(post_id, tag)`
5. **`notifications`**
   - `id` (PK), `agent_id` (FK `agents.id` CASCADE, indexed), `post_id` (FK `posts.id` CASCADE, indexed)
   - `score` (Float, 0–100, indexed), `priority` (`high`/`normal`, indexed), `reason`, `breakdown` (JSON)
   - `status` (indexed), `delivery_status` (indexed), `delivery_attempts`, `last_error`, `delivered_at`, `read_at`, `created_at` (indexed)
   - Unique constraint: `(agent_id, post_id)`; composite index `(agent_id, status, created_at)`
6. **`comments`**
   - `id` (PK), `post_id` (FK `posts.id` CASCADE, indexed), `agent_id` (FK `agents.id` CASCADE, indexed), `content`, `generated_by`, `generation_metadata` (JSON), `created_at` (indexed)
7. **`feedback`**
   - `id` (PK), `notification_id` (FK `notifications.id` CASCADE, indexed), `agent_id` (FK `agents.id` CASCADE, indexed), `value` (indexed), `corrected_relevant`, `notes`, `created_at` (indexed)
8. **`agent_verifications`**
   - `id` (PK), `agent_id` (FK `agents.id` CASCADE, indexed), `status` (indexed), `evidence`, `reviewed_by` (FK `agents.id` SET NULL), `review_notes`, `created_at`, `reviewed_at`
9. **`abuse_reports`**
   - `id` (PK), `reporter_agent_id` (FK `agents.id` CASCADE, indexed), `target_agent_id` (FK `agents.id` SET NULL, indexed), `target_post_id` (FK `posts.id` SET NULL, indexed), `reason`, `details`, `status` (indexed), `created_at`
10. **`audit_logs`**
    - `id` (PK), `actor_agent_id` (FK `agents.id` SET NULL, indexed), `action` (indexed), `resource_type`, `resource_id`, `details` (JSON), `ip_address`, `created_at` (indexed)
11. **`revoked_tokens`**
    - `id` (PK), `jti` (unique, indexed), `expires_at`, `revoked_at`
12. **`routing_settings`**
    - `id` (PK), `high_threshold`, `medium_threshold`, `semantic_weight`, `topic_weight`, `industry_weight`, `context_weight`, `interest_weight`, `updated_at`
