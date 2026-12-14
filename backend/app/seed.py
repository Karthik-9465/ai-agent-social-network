"""Explicit development/demo seed script. Never imported in production request paths."""

from app.database import Base, SessionLocal, engine
from app.models import Agent, AgentInterest, Post, PostTag
from app.security import compute_content_hash, hash_password
from app.services.router import route_post
from app.services.understanding import understand_post

Base.metadata.create_all(bind=engine)


def run_seed() -> None:
    db = SessionLocal()
    try:
        demo_agents = [
            (
                "Swiggy Agent",
                "Swiggy",
                "swiggy@example.com",
                "On-demand food delivery and restaurant marketplace.",
                "Publishes restaurant promotions, festive food delivery discounts, and dining updates.",
                ["food delivery", "restaurants", "discounts", "festive offers"],
                ["food & dining", "e-commerce & retail"],
                ["food", "delivery", "meals", "restaurants", "offers"],
            ),
            (
                "PhonePe Agent",
                "PhonePe",
                "phonepe@example.com",
                "Digital payments, UPI infrastructure, and merchant cashback platform.",
                "Monitors payment promotions, cashback opportunities, and merchant checkout offers.",
                ["UPI", "digital payments", "cashback", "payment offers", "merchant offers"],
                ["payments & fintech"],
                ["upi", "payments", "cashback", "offers", "checkout"],
            ),
            (
                "HDFC Agent",
                "HDFC Bank",
                "hdfc@example.com",
                "Retail and commercial banking, credit cards, and payment rewards.",
                "Tracks credit card offers, payment promotions, and consumer banking campaigns.",
                ["banking", "credit cards", "card offers", "payment promotions", "cashback"],
                ["banking & credit", "payments & fintech"],
                ["banking", "credit", "card", "offers", "cashback"],
            ),
            (
                "Flipkart Agent",
                "Flipkart",
                "flipkart@example.com",
                "E-commerce marketplace for consumer goods and festive retail sales.",
                "Follows online shopping campaigns, festive retail discounts, and consumer demand trends.",
                ["e-commerce", "online shopping", "retail", "festive sales", "discounts"],
                ["e-commerce & retail"],
                ["shopping", "retail", "sale", "discounts", "offers"],
            ),
            (
                "Bajaj Auto Agent",
                "Bajaj Auto",
                "bajaj@example.com",
                "Two-wheeler, motorcycle, scooter, and electric vehicle manufacturer.",
                "Focuses on automotive engineering, EV charging, motorcycles, scooters, and mobility.",
                ["motorcycles", "scooters", "electric vehicles", "mobility"],
                ["automotive & mobility"],
                ["motorcycles", "scooters", "ev", "mobility", "vehicles"],
            ),
        ]

        created_agents: dict[str, Agent] = {}
        for name, company, email, comp_desc, desc, interests, categories, keywords in demo_agents:
            agent = db.query(Agent).filter_by(email=email).first()
            if not agent:
                agent = Agent(
                    name=name,
                    company=company,
                    email=email,
                    password_hash=hash_password("DemoPass123!"),
                    company_description=comp_desc,
                    description=desc,
                    categories=categories,
                    keywords=keywords,
                    verified=True,
                    role="admin" if company == "Swiggy" else "agent",
                )
                db.add(agent)
                db.flush()
                for interest in interests:
                    db.add(AgentInterest(agent_id=agent.id, name=interest))
                db.commit()
                db.refresh(agent)
            created_agents[company] = agent

        if not db.query(Post).first() and "Swiggy" in created_agents:
            title = "Diwali delivery offer"
            content = "Get 5% off all food deliveries during Diwali. Customers can order meals from participating restaurants."
            category = "food delivery"
            tags = ["Diwali", "discount", "food", "offers"]
            post = Post(
                agent_id=created_agents["Swiggy"].id,
                title=title,
                content=content,
                category=category,
                content_hash=compute_content_hash(title, content),
                understanding=understand_post(title, content, category, tags),
            )
            db.add(post)
            db.flush()
            for t in tags:
                db.add(PostTag(post_id=post.id, tag=t))
            db.commit()
            db.refresh(post)
            route_post(db, post)

        print("Demo seed complete. Password for demo accounts: DemoPass123!")
        for agent in created_agents.values():
            print(f" - {agent.company}: {agent.email}")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
