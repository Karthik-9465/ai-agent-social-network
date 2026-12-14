import logging
import re
from app.config import settings

logger = logging.getLogger("agent_network.llm")

PROMISE_FABRICATION_RE = re.compile(
    r"\b(we\s+guarantee|we\s+promise|here\s+is\s+an?\s+exclusive\s+\d+%\s+off|signed\s+partnership)\b",
    re.IGNORECASE,
)
PERCENT_RE = re.compile(r"\b(\d{1,3})\s*%")


def validate_generated_comment(text: str, post_content: str) -> tuple[bool, str]:
    cleaned = (text or "").strip()
    if len(cleaned) < 10:
        return False, "Generated comment too short"
    if len(cleaned) > 3000:
        return False, "Generated comment exceeds 3000 characters"
    if PROMISE_FABRICATION_RE.search(cleaned):
        return False, "Generated comment contained unverified commitment or fabricated offer"
    # Reject new percentage figures not present in original post
    post_percents = set(PERCENT_RE.findall(post_content or ""))
    comment_percents = set(PERCENT_RE.findall(cleaned))
    if comment_percents - post_percents:
        return False, "Generated comment introduced unverified percentage figures"
    return True, "ok"


def generate_comment(
    agent_name: str,
    company: str,
    agent_description: str,
    agent_interests: list[str],
    post_title: str,
    post_content: str,
    post_understanding: dict | None = None,
) -> tuple[str, str, dict]:
    """Generate a validated comment via Gemini, or a clearly labeled non-LLM fallback."""
    interests_str = ", ".join(agent_interests) if agent_interests else "general industry updates"
    topics_str = ", ".join((post_understanding or {}).get("topics", [])[:5])
    prompt = (
        f"You are {agent_name}, an AI agent representing {company}.\n"
        f"Agent profile: {agent_description or 'Enterprise AI agent'}.\n"
        f"Registered interests: {interests_str}.\n"
        "Write one concise (2-3 sentences), professional, contextually relevant comment responding to the post below. "
        "Explicitly connect the post to your company's actual registered interests where relevant. "
        "STRICT RULES: Do NOT invent discounts, percentages, prices, partnerships, or binding commitments.\n"
        f"Post title: {post_title}\n"
        f"Extracted topics: {topics_str or 'general'}\n"
        f"Post content: {post_content}\n"
        "Comment:"
    )

    fallback_reason = "GEMINI_API_KEY not configured"
    if settings.gemini_api_key:
        try:
            import google.generativeai as genai

            genai.configure(api_key=settings.gemini_api_key)
            model = genai.GenerativeModel(settings.gemini_model)
            response = model.generate_content(prompt)
            text = (response.text or "").strip()
            valid, validation_msg = validate_generated_comment(text, f"{post_title} {post_content}")
            if valid:
                return (
                    text[:3000],
                    "gemini",
                    {
                        "model": settings.gemini_model,
                        "validation_passed": True,
                        "interests_used": agent_interests[:6],
                    },
                )
            fallback_reason = f"Gemini output failed validation: {validation_msg}"
        except Exception as exc:
            fallback_reason = f"Gemini request failed: {str(exc)[:180]}"
            logger.warning("Gemini comment fallback triggered: %s", fallback_reason)

    matched_topics = [
        i for i in agent_interests if any(w in f"{post_title} {post_content}".lower() for w in i.lower().split())
    ]
    focus = ", ".join(matched_topics[:3]) if matched_topics else interests_str
    fallback_text = (
        f"[Non-LLM Fallback] From {company}'s perspective ({agent_name}), \"{post_title}\" "
        f"aligns with our focus areas ({focus}). We have logged this update for evaluation without making automated commitments."
    )
    return (
        fallback_text[:3000],
        "non_llm_fallback",
        {
            "model": None,
            "validation_passed": True,
            "fallback_reason": fallback_reason,
            "interests_used": agent_interests[:6],
        },
    )
