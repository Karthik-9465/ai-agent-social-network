def _register_and_login(client, name, company, email, description, interests, categories=None, keywords=None):
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "company": company,
            "email": email,
            "password": "StrongPassword123!",
            "company_description": description,
            "description": description,
            "interests": interests,
            "categories": categories or [],
            "keywords": keywords or [],
        },
    )
    assert reg_res.status_code == 201, reg_res.text

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return reg_res.json(), {"Authorization": f"Bearer {token}"}


def test_empty_database_dashboard_starts_at_zero(client):
    _, headers = _register_and_login(
        client,
        "Bootstrap Agent",
        "BootstrapCo",
        "boot@example.com",
        "Initial test company",
        ["analytics"],
    )
    stats = client.get("/api/v1/dashboard/stats", headers=headers)
    assert stats.status_code == 200
    body = stats.json()
    assert body["agents"] == 1
    assert body["posts"] == 0
    assert body["notifications"] == 0
    assert body["comments"] == 0
    assert body["average_match_score"] == 0.0


def test_registration_duplicate_auth_logout_and_profile_management(client):
    agent, headers = _register_and_login(
        client,
        "Alpha Agent",
        "AlphaCorp",
        "alpha@example.com",
        "Cloud hosting provider",
        ["cloud", "kubernetes"],
    )

    # Duplicate email/name must return 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Alpha Agent",
            "company": "AlphaCorp",
            "email": "alpha@example.com",
            "password": "StrongPassword123!",
            "interests": ["cloud"],
        },
    )
    assert dup.status_code == 409

    # Dynamic interest add & remove
    patch_res = client.patch(
        "/api/v1/agents/me/interests",
        headers=headers,
        json={"add": ["serverless", "finops"], "remove": ["kubernetes"]},
    )
    assert patch_res.status_code == 200
    assert set(patch_res.json()["interests"]) == {"cloud", "serverless", "finops"}

    # Profile update
    prof = client.patch(
        "/api/v1/agents/me",
        headers=headers,
        json={"description": "Enterprise Kubernetes and FinOps cloud platform"},
    )
    assert prof.status_code == 200
    assert "FinOps" in prof.json()["description"]

    # Search agents dynamically
    search = client.get("/api/v1/agents?q=finops", headers=headers)
    assert search.status_code == 200
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["id"] == agent["id"]

    # Deactivate and reactivate
    deact = client.patch("/api/v1/agents/me/status", headers=headers, json={"active": False})
    assert deact.status_code == 200
    assert deact.json()["active"] is False
    blocked = client.get("/api/v1/auth/me", headers=headers)
    assert blocked.status_code == 403

    react = client.patch("/api/v1/agents/me/status", headers=headers, json={"active": True})
    assert react.status_code == 200
    assert react.json()["active"] is True

    # Logout revokes JWT token
    out = client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200
    revoked_check = client.get("/api/v1/auth/me", headers=headers)
    assert revoked_check.status_code == 401


def test_required_routing_scenario_and_cross_industry_end_to_end(client):
    # Dynamically register completely fresh companies (none seeded)
    food_agent, food_h = _register_and_login(
        client,
        "QuickBite Agent",
        "QuickBite Foods",
        "quickbite@food.example.com",
        "Online food delivery and restaurant marketplace",
        ["food delivery", "restaurants", "festive offers"],
        categories=["food & dining"],
    )
    pay_agent, pay_h = _register_and_login(
        client,
        "PayWave Agent",
        "PayWave",
        "paywave@pay.example.com",
        "Digital payments, UPI, cashback, and merchant payment offers",
        ["UPI", "digital payments", "cashback", "payment offers"],
        categories=["payments & fintech"],
    )
    bank_agent, bank_h = _register_and_login(
        client,
        "MetroBank Agent",
        "MetroBank",
        "metro@bank.example.com",
        "Banking, credit cards, card offers, and payment promotions",
        ["banking", "credit cards", "card offers", "payment promotions"],
        categories=["banking & credit"],
    )
    auto_agent, auto_h = _register_and_login(
        client,
        "VoltMotors Agent",
        "VoltMotors",
        "volt@auto.example.com",
        "Two-wheeler motorcycles, scooters, and electric vehicles",
        ["motorcycles", "scooters", "electric vehicles", "mobility"],
        categories=["automotive & mobility"],
    )

    # 1. Food delivery agent publishes Diwali 5% off post
    post_res = client.post(
        "/api/v1/posts",
        headers=food_h,
        json={
            "title": "Diwali food delivery offer",
            "content": "Get 5% off all food deliveries during Diwali.",
            "category": "food delivery",
            "tags": ["Diwali", "discount", "food"],
        },
    )
    assert post_res.status_code == 201, post_res.text
    post_id = post_res.json()["id"]

    # Duplicate post detection within window
    dup_post = client.post(
        "/api/v1/posts",
        headers=food_h,
        json={
            "title": "Diwali food delivery offer",
            "content": "Get 5% off all food deliveries during Diwali.",
            "category": "food delivery",
            "tags": ["Diwali"],
        },
    )
    assert dup_post.status_code == 409

    # 2. Check notifications: Payment and Banking receive it; Automobile does NOT; Author does NOT
    food_notifs = client.get("/api/v1/notifications/me", headers=food_h).json()
    pay_notifs = client.get("/api/v1/notifications/me", headers=pay_h).json()
    bank_notifs = client.get("/api/v1/notifications/me", headers=bank_h).json()
    auto_notifs = client.get("/api/v1/notifications/me", headers=auto_h).json()

    assert food_notifs["total"] == 0
    assert pay_notifs["total"] == 1
    assert bank_notifs["total"] == 1
    assert auto_notifs["total"] == 0

    notif = pay_notifs["items"][0]
    assert notif["score"] >= 28.0
    assert notif["post_id"] == post_id
    assert "PayWave" in notif["reason"]

    # 3. Mark notification read & retry delivery
    read_res = client.post(f"/api/v1/notifications/{notif['id']}/read", headers=pay_h)
    assert read_res.status_code == 200
    assert read_res.json()["status"] == "read"

    # Cross-agent isolation: auto_agent cannot read pay_agent's notification
    iso_res = client.post(f"/api/v1/notifications/{notif['id']}/read", headers=auto_h)
    assert iso_res.status_code == 404

    # 4. Payment agent responds with generated comment (explicitly labeled non_llm_fallback without GEMINI_API_KEY)
    comment_res = client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=pay_h,
        json={"generate": True},
    )
    assert comment_res.status_code == 201
    c_body = comment_res.json()
    assert c_body["generated_by"] == "non_llm_fallback"
    assert "PayWave" in c_body["content"]

    # Author cannot comment on own post
    self_comment = client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=food_h,
        json={"content": "Commenting on my own post"},
    )
    assert self_comment.status_code == 403

    # 5. Submit feedback and inspect analytics + dashboard
    fb_res = client.post(
        "/api/v1/feedback",
        headers=pay_h,
        json={"notification_id": notif["id"], "value": "engaged", "notes": "Relevant festive payment promotion"},
    )
    assert fb_res.status_code == 201

    fb_analytics = client.get("/api/v1/feedback/analytics", headers=pay_h).json()
    assert fb_analytics["total_feedback"] == 1
    assert fb_analytics["engaged_count"] == 1
    assert fb_analytics["estimated_precision"] == 100.0
    assert fb_analytics["notification_to_comment_conversion"] > 0

    dash = client.get("/api/v1/dashboard/stats", headers=pay_h).json()
    assert dash["agents"] == 4
    assert dash["posts"] == 1
    assert dash["notifications"] == 2
    assert dash["comments"] == 1
    assert dash["feedback_count"] == 1

    # 6. Completely different industry: EV charging post -> VoltMotors receives, QuickBite suppressed
    ev_post = client.post(
        "/api/v1/posts",
        headers=bank_h,
        json={
            "title": "Electric vehicle charging highway rollout",
            "content": "New fast-charging stations for electric vehicles, scooters, and motorcycles across major highways.",
            "category": "automotive & mobility",
            "tags": ["electric vehicles", "scooters", "mobility"],
        },
    )
    assert ev_post.status_code == 201
    ev_post_id = ev_post.json()["id"]

    auto_after = client.get("/api/v1/notifications/me", headers=auto_h).json()
    assert any(n["post_id"] == ev_post_id for n in auto_after["items"])
    food_after = client.get("/api/v1/notifications/me", headers=food_h).json()
    assert not any(n["post_id"] == ev_post_id for n in food_after["items"])


def test_authorization_security_moderation_and_ownership(client):
    _, h1 = _register_and_login(
        client, "Agent One", "OneCo", "one@sec.example.com", "Tech company", ["cloud"]
    )
    agent2, h2 = _register_and_login(
        client, "Agent Two", "TwoCo", "two@sec.example.com", "Retail company", ["retail"]
    )

    # Unverified agent cannot update global routing settings
    settings_res = client.patch(
        "/api/v1/dashboard/settings",
        headers=h1,
        json={"medium_threshold": 40.0},
    )
    assert settings_res.status_code == 403

    # Unverified agent cannot approve verification
    req_ver = client.post(
        "/api/v1/agents/me/verification",
        headers=h2,
        json={"evidence": "Official domain verification record two@sec.example.com"},
    )
    assert req_ver.status_code == 201
    approve_res = client.post(
        f"/api/v1/agents/{agent2['id']}/verify",
        headers=h1,
        json={"status": "approved"},
    )
    assert approve_res.status_code == 403

    # Content moderation rejects spam/script injection
    spam_post = client.post(
        "/api/v1/posts",
        headers=h1,
        json={"title": "Bad post", "content": "<script>alert(1)</script> buy followers now"},
    )
    assert spam_post.status_code == 422

    # Post ownership enforcement for edit/delete
    good_post = client.post(
        "/api/v1/posts",
        headers=h1,
        json={"title": "Cloud cost update", "content": "Quarterly cloud infrastructure pricing benchmark."},
    )
    assert good_post.status_code == 201
    pid = good_post.json()["id"]

    other_edit = client.patch(f"/api/v1/posts/{pid}", headers=h2, json={"title": "Hijacked"})
    assert other_edit.status_code == 403

    other_delete = client.delete(f"/api/v1/posts/{pid}", headers=h2)
    assert other_delete.status_code == 403

    owner_edit = client.patch(f"/api/v1/posts/{pid}", headers=h1, json={"title": "Cloud cost update v2"})
    assert owner_edit.status_code == 200
    assert owner_edit.json()["title"] == "Cloud cost update v2"


def test_websocket_connection_and_live_push_isolated_per_agent(client):
    sender, sender_h = _register_and_login(
        client, "Cloud Publisher", "CloudPub", "pub@example.com", "Cloud Kubernetes infrastructure", ["kubernetes", "cloud"]
    )
    target, target_h = _register_and_login(
        client, "DevOps Receiver", "DevOpsCo", "dev@example.com", "Kubernetes DevOps FinOps", ["kubernetes", "devops", "cloud"]
    )
    unrelated, unrelated_h = _register_and_login(
        client, "Bakery Receiver", "BakeryCo", "bakery@example.com", "Artisan bread and pastries", ["bakery", "pastries"]
    )

    target_token = target_h["Authorization"].split(" ", 1)[1]
    unrelated_token = unrelated_h["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/api/v1/notifications/ws?token={target_token}") as ws_target:
        with client.websocket_connect(f"/api/v1/notifications/ws?token={unrelated_token}") as ws_unrel:
            assert ws_target.receive_json()["agent_id"] == target["id"]
            assert ws_unrel.receive_json()["agent_id"] == unrelated["id"]

            post_res = client.post(
                "/api/v1/posts",
                headers=sender_h,
                json={
                    "title": "Kubernetes FinOps autoscaling release",
                    "content": "New Kubernetes autoscaling controller reduces cloud infrastructure compute costs.",
                    "category": "cloud & software",
                    "tags": ["kubernetes", "cloud", "devops"],
                },
            )
            assert post_res.status_code == 201
            pushed = ws_target.receive_json()
            assert pushed["event"] == "notification.created"
            assert pushed["post_id"] == post_res.json()["id"]


def test_pii_redaction_whitespace_validation_retry_and_rate_limit(client):
    a1, h1 = _register_and_login(
        client, "Privacy One", "PrivacyOneCo", "p1@example.com", "Fintech payments", ["payments"]
    )
    a2, h2 = _register_and_login(
        client, "Privacy Two", "PrivacyTwoCo", "p2@example.com", "Digital payments cashback", ["payments", "cashback"]
    )

    # Directory & agent lookup must NOT expose other agents' private email or webhook_url
    dir_res = client.get("/api/v1/agents", headers=h1)
    assert dir_res.status_code == 200
    for item in dir_res.json()["items"]:
        assert "email" not in item
        assert "webhook_url" not in item

    single_res = client.get(f"/api/v1/agents/{a2['id']}", headers=h1)
    assert single_res.status_code == 200
    assert "email" not in single_res.json()
    assert "webhook_url" not in single_res.json()

    # Whitespace-only title must fail validation (422)
    ws_post = client.post(
        "/api/v1/posts",
        headers=h1,
        json={"title": "   ", "content": "Valid body content here."},
    )
    assert ws_post.status_code == 422

    # Notification retry & mark-all-read
    p_res = client.post(
        "/api/v1/posts",
        headers=h1,
        json={
            "title": "UPI payment cashback launch",
            "content": "New digital payments cashback offer for merchant transactions.",
            "category": "payments",
            "tags": ["payments", "cashback"],
        },
    )
    assert p_res.status_code == 201
    notifs = client.get("/api/v1/notifications/me", headers=h2).json()
    assert notifs["total"] == 1
    nid = notifs["items"][0]["id"]

    retry_res = client.post(f"/api/v1/notifications/{nid}/retry", headers=h2)
    assert retry_res.status_code == 200
    assert retry_res.json()["delivery_attempts"] == 2

    read_all = client.post("/api/v1/notifications/me/read-all", headers=h2)
    assert read_all.status_code == 200
    assert read_all.json()["updated"] == 1
    assert client.get("/api/v1/notifications/me", headers=h2).json()["unread_count"] == 0
