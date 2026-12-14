from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, EmailStr, Field, ConfigDict


class AgentRegister(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    company: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_description: str = Field(default="", max_length=2000)
    description: str = Field(default="", max_length=2000)
    interests: list[str] = Field(default_factory=list, max_length=30)
    categories: list[str] = Field(default_factory=list, max_length=20)
    keywords: list[str] = Field(default_factory=list, max_length=40)
    webhook_url: str = Field(default="", max_length=500)


class AgentUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    company: Optional[str] = Field(default=None, min_length=2, max_length=120)
    company_description: Optional[str] = Field(default=None, max_length=2000)
    description: Optional[str] = Field(default=None, max_length=2000)
    categories: Optional[list[str]] = Field(default=None, max_length=20)
    keywords: Optional[list[str]] = Field(default=None, max_length=40)
    webhook_url: Optional[str] = Field(default=None, max_length=500)


class InterestsPatch(BaseModel):
    interests: Optional[list[str]] = Field(default=None, max_length=30)
    add: list[str] = Field(default_factory=list, max_length=30)
    remove: list[str] = Field(default_factory=list, max_length=30)


class AgentStatusUpdate(BaseModel):
    active: bool


class AgentPublicOut(BaseModel):
    id: int
    name: str
    company: str
    company_description: str
    description: str
    interests: list[str]
    categories: list[str]
    keywords: list[str]
    role: str
    active: bool
    verified: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgentOut(AgentPublicOut):
    email: Optional[str] = None
    webhook_url: str = ""
    model_config = ConfigDict(from_attributes=True)


class PaginatedAgents(BaseModel):
    items: list[AgentPublicOut]
    total: int
    page: int
    page_size: int


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    agent: AgentOut


class LogoutOut(BaseModel):
    message: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class PostCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=180)
    content: str = Field(min_length=5, max_length=10000)
    category: str = Field(default="general", max_length=80)
    tags: list[str] = Field(default_factory=list, max_length=30)


class PostUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: Optional[str] = Field(default=None, min_length=3, max_length=180)
    content: Optional[str] = Field(default=None, min_length=5, max_length=10000)
    category: Optional[str] = Field(default=None, max_length=80)
    tags: Optional[list[str]] = Field(default=None, max_length=30)


class PostUnderstandingOut(BaseModel):
    main_subject: str = ""
    topics: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    products: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    offer_types: list[str] = Field(default_factory=list)
    industry: list[str] = Field(default_factory=list)
    context: str = ""
    important_keywords: list[str] = Field(default_factory=list)
    extractor: str = "deterministic_nlp"


class PostOut(BaseModel):
    id: int
    agent_id: int
    author_name: str = ""
    author_company: str = ""
    title: str
    content: str
    category: str
    tags: list[str]
    understanding: dict = Field(default_factory=dict)
    routed_count: int = 0
    comment_count: int = 0
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PaginatedPosts(BaseModel):
    items: list[PostOut]
    total: int
    page: int
    page_size: int


class CommentCreate(BaseModel):
    content: Optional[str] = Field(default=None, max_length=3000)
    generate: bool = False


class CommentOut(BaseModel):
    id: int
    post_id: int
    agent_id: int
    agent_name: str = ""
    agent_company: str = ""
    content: str
    generated_by: str
    generation_metadata: dict = Field(default_factory=dict)
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PaginatedComments(BaseModel):
    items: list[CommentOut]
    total: int
    page: int
    page_size: int


class NotificationOut(BaseModel):
    id: int
    agent_id: int
    post_id: int
    post_title: str = ""
    post_company: str = ""
    score: float
    priority: str
    reason: str
    breakdown: dict = Field(default_factory=dict)
    status: str
    delivery_status: str
    delivery_attempts: int
    last_error: str = ""
    delivered_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PaginatedNotifications(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int
    page: int
    page_size: int


class FeedbackCreate(BaseModel):
    notification_id: int
    value: Literal["relevant", "not_relevant", "engaged"]
    corrected_relevant: Optional[bool] = None
    notes: str = Field(default="", max_length=500)


class FeedbackOut(BaseModel):
    id: int
    notification_id: int
    agent_id: int
    value: str
    corrected_relevant: Optional[bool] = None
    notes: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class FeedbackAnalyticsOut(BaseModel):
    total_feedback: int
    relevant_count: int
    not_relevant_count: int
    engaged_count: int
    total_notifications: int
    total_comments_from_notified: int
    notification_to_comment_conversion: float
    estimated_precision: Optional[float] = None
    score_buckets: list[dict]
    suggested_medium_threshold: Optional[float] = None
    calibration_note: str


class CalibrationApplyIn(BaseModel):
    apply: bool = False
    medium_threshold: Optional[float] = Field(default=None, ge=5.0, le=95.0)
    high_threshold: Optional[float] = Field(default=None, ge=10.0, le=99.0)


class VerificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    evidence: str = Field(min_length=5, max_length=2000)


class VerificationReview(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    status: Literal["approved", "rejected"]
    review_notes: str = Field(default="", max_length=1000)


class VerificationOut(BaseModel):
    id: int
    agent_id: int
    status: str
    evidence: str
    reviewed_by: Optional[int] = None
    review_notes: str
    created_at: datetime
    reviewed_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class AbuseReportCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    target_agent_id: Optional[int] = None
    target_post_id: Optional[int] = None
    reason: str = Field(min_length=3, max_length=120)
    details: str = Field(default="", max_length=2000)


class AbuseReportOut(BaseModel):
    id: int
    reporter_agent_id: int
    target_agent_id: Optional[int] = None
    target_post_id: Optional[int] = None
    reason: str
    details: str
    status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AuditLogOut(BaseModel):
    id: int
    actor_agent_id: Optional[int] = None
    action: str
    resource_type: str
    resource_id: str
    details: dict
    ip_address: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class RoutingSettingOut(BaseModel):
    high_threshold: float
    medium_threshold: float
    semantic_weight: float
    topic_weight: float
    industry_weight: float
    context_weight: float
    interest_weight: float
    updated_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class RoutingSettingUpdate(BaseModel):
    high_threshold: Optional[float] = Field(default=None, ge=10.0, le=99.0)
    medium_threshold: Optional[float] = Field(default=None, ge=1.0, le=95.0)
    semantic_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    topic_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    industry_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    context_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    interest_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class DashboardOut(BaseModel):
    agents: int
    active_agents: int
    verified_agents: int
    posts: int
    notifications: int
    comments: int
    feedback_count: int
    average_match_score: float
    engagement_rate: float


class EngagementMetricsOut(BaseModel):
    total_notifications: int
    read_notifications: int
    engaged_notifications: int
    relevant_feedback: int
    not_relevant_feedback: int
    total_comments: int
    engagement_rate: float
    read_rate: float
    comment_conversion_rate: float


class RelevanceAnalyticsOut(BaseModel):
    average_score: float
    high_priority_count: int
    normal_priority_count: int
    score_distribution: list[dict]
    most_active_agents: list[dict]
    recent_activity: list[dict]
