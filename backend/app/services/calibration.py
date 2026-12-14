from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Comment, Feedback, Notification, RoutingSetting
from app.services.router import get_or_create_routing_settings


def compute_feedback_analytics(db: Session) -> dict:
    total_feedback = db.query(Feedback).count()
    relevant_count = db.query(Feedback).filter(Feedback.value == "relevant").count()
    not_relevant_count = db.query(Feedback).filter(Feedback.value == "not_relevant").count()
    engaged_count = db.query(Feedback).filter(Feedback.value == "engaged").count()

    total_notifications = db.query(Notification).count()
    # Count comments written by agents who were notified on that post
    notified_pairs = db.query(Notification.agent_id, Notification.post_id).subquery()
    total_comments_from_notified = (
        db.query(Comment)
        .join(
            notified_pairs,
            (Comment.agent_id == notified_pairs.c.agent_id)
            & (Comment.post_id == notified_pairs.c.post_id),
        )
        .count()
    )
    conversion = round(
        (total_comments_from_notified / total_notifications) * 100.0, 2
    ) if total_notifications else 0.0

    positive = relevant_count + engaged_count
    labeled = positive + not_relevant_count
    estimated_precision = round((positive / labeled) * 100.0, 2) if labeled > 0 else None

    # Score buckets across all notifications
    buckets = [
        {"label": "0-25", "min": 0.0, "max": 25.0, "notifications": 0, "positive_feedback": 0, "negative_feedback": 0},
        {"label": "25-50", "min": 25.0, "max": 50.0, "notifications": 0, "positive_feedback": 0, "negative_feedback": 0},
        {"label": "50-75", "min": 50.0, "max": 75.0, "notifications": 0, "positive_feedback": 0, "negative_feedback": 0},
        {"label": "75-100", "min": 75.0, "max": 100.1, "notifications": 0, "positive_feedback": 0, "negative_feedback": 0},
    ]

    all_notifications = db.query(Notification).all()
    feedback_by_notif: dict[int, list[Feedback]] = {}
    for fb in db.query(Feedback).all():
        feedback_by_notif.setdefault(fb.notification_id, []).append(fb)

    scores_not_relevant: list[float] = []
    scores_relevant: list[float] = []
    for n in all_notifications:
        for b in buckets:
            if b["min"] <= n.score < b["max"]:
                b["notifications"] += 1
                for fb in feedback_by_notif.get(n.id, []):
                    if fb.value in ("relevant", "engaged"):
                        b["positive_feedback"] += 1
                        scores_relevant.append(n.score)
                    elif fb.value == "not_relevant":
                        b["negative_feedback"] += 1
                        scores_not_relevant.append(n.score)
                break

    cfg = get_or_create_routing_settings(db)
    suggested_threshold = None
    calibration_note = (
        "At least 5 labeled feedback records are needed before recommending an offline threshold adjustment."
    )
    if labeled >= 5:
        if not_relevant_count > positive and scores_not_relevant:
            avg_neg = sum(scores_not_relevant) / len(scores_not_relevant)
            suggested_threshold = round(min(85.0, max(cfg.medium_threshold + 2.0, avg_neg + 3.0)), 1)
            calibration_note = (
                f"Irrelevant feedback ratio is elevated ({not_relevant_count}/{labeled}). "
                f"Offline analysis suggests raising medium_threshold to {suggested_threshold}."
            )
        elif positive > not_relevant_count and estimated_precision is not None and estimated_precision >= 80.0:
            suggested_threshold = cfg.medium_threshold
            calibration_note = (
                f"Precision on labeled notifications is {estimated_precision}%. "
                f"Current medium_threshold ({cfg.medium_threshold}) is well calibrated."
            )
        else:
            suggested_threshold = round(min(70.0, cfg.medium_threshold + 1.5), 1)
            calibration_note = (
                f"Mixed feedback ({positive} positive vs {not_relevant_count} negative). "
                f"Review score buckets before applying suggested threshold {suggested_threshold}."
            )

    return {
        "total_feedback": total_feedback,
        "relevant_count": relevant_count,
        "not_relevant_count": not_relevant_count,
        "engaged_count": engaged_count,
        "total_notifications": total_notifications,
        "total_comments_from_notified": total_comments_from_notified,
        "notification_to_comment_conversion": conversion,
        "estimated_precision": estimated_precision,
        "score_buckets": [
            {k: v for k, v in b.items() if k not in ("min", "max")}
            for b in buckets
        ],
        "suggested_medium_threshold": suggested_threshold,
        "calibration_note": calibration_note,
    }


def apply_threshold_calibration(
    db: Session,
    cfg: RoutingSetting,
    medium_threshold: float | None,
    high_threshold: float | None,
) -> RoutingSetting:
    if medium_threshold is not None:
        cfg.medium_threshold = medium_threshold
    if high_threshold is not None:
        cfg.high_threshold = max(high_threshold, cfg.medium_threshold + 5.0)
    db.commit()
    db.refresh(cfg)
    return cfg
