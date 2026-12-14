from types import SimpleNamespace
from app.services.relevance import RelevanceEngine
from app.services.understanding import understand_post
from app.services.llm import validate_generated_comment


def _fake_agent(name, company, description, interests, categories=None, keywords=None):
    return SimpleNamespace(
        id=1,
        name=name,
        company=company,
        company_description=description,
        description=description,
        interests=interests,
        categories=categories or [],
        keywords=keywords or [],
    )


def test_post_understanding_extracts_offer_and_industry():
    u = understand_post(
        "Diwali food delivery offer",
        "Get 5% off all food deliveries during Diwali.",
        "food delivery",
        ["Diwali", "discount"],
    )
    assert u["main_subject"] == "Diwali food delivery offer"
    assert "percentage_discount" in u["offer_types"]
    assert "seasonal_campaign" in u["offer_types"]
    assert "food & dining" in u["industry"]
    assert u["extractor"] == "deterministic_nlp"


def test_relevance_scoring_prioritizes_payment_and_banking_over_automobile():
    engine = RelevanceEngine()
    title = "Diwali food delivery offer"
    content = "Get 5% off all food deliveries during Diwali."
    understanding = understand_post(title, content, "food delivery", ["Diwali", "discount"])
    enriched = f"{title} {content} {' '.join(understanding['topics'])} {' '.join(understanding['offer_types'])}"

    payment_agent = _fake_agent(
        "Pay Agent",
        "PayCorp",
        "Digital payments, UPI, cashback, and merchant offers",
        ["digital payments", "UPI", "cashback", "payment offers"],
        categories=["payments & fintech"],
    )
    bank_agent = _fake_agent(
        "Bank Agent",
        "BankCorp",
        "Credit cards, card offers, payment promotions, and banking",
        ["credit cards", "card offers", "payment promotions", "cashback"],
        categories=["banking & credit"],
    )
    auto_agent = _fake_agent(
        "Auto Agent",
        "AutoCorp",
        "Motorcycles, scooters, electric vehicles, and mobility engineering",
        ["motorcycles", "scooters", "electric vehicles"],
        categories=["automotive & mobility"],
    )

    weights = {"semantic": 0.35, "topic": 0.20, "industry": 0.15, "context": 0.15, "interest": 0.15}
    candidates = engine.retrieve_candidates(enriched, understanding, [payment_agent, bank_agent, auto_agent])
    scores = {}
    for agent, sem in candidates:
        score, breakdown, reason = engine.score_candidate(enriched, understanding, agent, sem, weights)
        scores[agent.company] = (score, breakdown, reason)

    assert scores["PayCorp"][0] >= 28.0
    assert scores["BankCorp"][0] >= 28.0
    assert scores["AutoCorp"][0] < 15.0
    assert scores["PayCorp"][0] > scores["AutoCorp"][0]
    assert "matched interests/terms" in scores["PayCorp"][2] or "post context" in scores["PayCorp"][2]


def test_llm_comment_validation_blocks_fabricated_percentages():
    ok, _ = validate_generated_comment(
        "Relevant update for our payment promotions team regarding the 5% Diwali offer.",
        "Get 5% off all food deliveries during Diwali.",
    )
    assert ok is True

    bad, reason = validate_generated_comment(
        "We also offer an extra 25% discount when paying today!",
        "Get 5% off all food deliveries during Diwali.",
    )
    assert bad is False
    assert "percentage" in reason.lower()


def test_36_pair_multi_industry_relevance_benchmark():
    engine = RelevanceEngine()
    agents = [
        _fake_agent("DineFlow Agent", "DineFlow", "Online food delivery and restaurant marketplace", ["food delivery", "restaurants", "festive offers", "discounts"], ["food & dining"], ["meals", "delivery", "dining"]),
        _fake_agent("PayPulse Agent", "PayPulse", "Digital payments and UPI merchant platform", ["UPI", "digital payments", "cashback", "payment offers"], ["payments & fintech"], ["upi", "checkout", "cashback"]),
        _fake_agent("CrestBank Agent", "CrestBank", "Retail banking and credit card issuer", ["banking", "credit cards", "card offers", "payment promotions"], ["banking & credit"], ["cards", "rewards", "banking"]),
        _fake_agent("VoltRide Agent", "VoltRide", "Electric two-wheeler and EV mobility manufacturer", ["motorcycles", "scooters", "electric vehicles", "mobility"], ["automotive & mobility"], ["ev", "charging", "vehicles"]),
        _fake_agent("KubeScale Agent", "KubeScale", "Cloud infrastructure and Kubernetes FinOps SaaS", ["kubernetes", "devops", "cloud", "finops"], ["cloud & software"], ["k8s", "compute", "infrastructure"]),
        _fake_agent("MediCarex Agent", "MediCarex", "Digital pharmacy and telehealth clinic network", ["healthcare", "pharmacy", "telehealth", "medical compliance"], ["healthcare & wellness"], ["clinic", "pharmacy", "diagnostics"]),
    ]
    for idx, ag in enumerate(agents, start=1):
        ag.id = idx

    posts = [
        ("Diwali food delivery offer", "Get 5% off all food deliveries during Diwali.", "food delivery", ["Diwali", "discount", "food"], {1, 2, 3}),
        ("Festive UPI merchant cashback campaign", "Merchants offering instant UPI cashback rewards on retail and dining checkout transactions.", "payments", ["UPI", "cashback", "merchant offers"], {1, 2, 3}),
        ("Highway EV fast-charging rollout", "New fast-charging stations for electric vehicles, scooters, and motorcycles across major highways.", "automotive & mobility", ["electric vehicles", "scooters", "mobility"], {4}),
        ("Kubernetes autoscaling cost guide", "Reduce cloud compute spend by 30% using Kubernetes cluster autoscaling and FinOps telemetry.", "cloud & software", ["kubernetes", "cloud", "finops"], {5}),
        ("Pharmacy cold-chain compliance advisory", "Updated medical compliance standards for digital pharmacy cold-chain logistics and clinic diagnostics.", "healthcare", ["pharmacy", "compliance", "diagnostics"], {6}),
        ("Co-branded dining and shopping card rewards", "New credit card rewards program covering restaurant dining offers and digital payment cashback.", "banking", ["credit cards", "card offers", "dining"], {1, 2, 3}),
    ]

    weights = {"semantic": 0.35, "topic": 0.20, "industry": 0.15, "context": 0.15, "interest": 0.15}
    tp = fp = tn = fn = 0
    for title, content, cat, tags, expected_ids in posts:
        u = understand_post(title, content, cat, tags)
        enriched = " ".join([title, content, cat, " ".join(tags), " ".join(u["topics"]), " ".join(u["services"]), " ".join(u["offer_types"]), u["context"]])
        for agent, sem in engine.retrieve_candidates(enriched, u, agents):
            score, bd, reason = engine.score_candidate(enriched, u, agent, sem, weights)
            pred = score >= 28.0
            actual = agent.id in expected_ids
            if pred and actual:
                tp += 1
            elif pred and not actual:
                fp += 1
            elif not pred and actual:
                fn += 1
            else:
                tn += 1
            if not bd["shared_industries"]:
                assert "industry alignment" not in reason

    assert tp + fp + tn + fn == 36
    assert fp == 0
    assert fn == 0