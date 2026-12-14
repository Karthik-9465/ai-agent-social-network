# Testing Guide

## Test Suite Overview

Located in `backend/tests/`:

- `conftest.py`: Creates an isolated temporary SQLite database per test run, resets the rate limiter before each test, and ensures production/dev databases are untouched.
- `test_relevance.py`:
  - `test_post_understanding_extracts_offer_and_industry`: Verifies Stage 1 NLP extraction of offer types, industry, and subject.
  - `test_relevance_scoring_prioritizes_payment_and_banking_over_automobile`: Verifies 0–100 scoring, evidence explanations, and suppression of unrelated domains.
  - `test_llm_comment_validation_blocks_fabricated_percentages`: Verifies LLM guardrail rejection of ungrounded discount percentages.
- `test_workflow_integration.py`:
  - `test_empty_database_dashboard_starts_at_zero`: Verifies zero hardcoded dashboard metrics on a clean database.
  - `test_registration_duplicate_auth_logout_and_profile_management`: Verifies registration, `409` duplicate check, dynamic interest add/remove, search, deactivate/reactivate, and JWT revocation.
  - `test_required_routing_scenario_and_cross_industry_end_to_end`: Full end-to-end test using dynamically registered agents (food delivery, payments, banking, automobile) for the Diwali 5% off post plus a cross-industry EV charging post, comments, feedback, and analytics.
  - `test_authorization_security_moderation_and_ownership`: Verifies unverified agent restrictions, moderation, and post edit/delete ownership.
  - `test_websocket_connection_isolated_per_agent`: Verifies authenticated WebSocket notification stream handshake.

## Running Tests (Windows)

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

## Frontend Build Check

```powershell
cd frontend
npm run build
```
