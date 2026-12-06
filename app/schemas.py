"""Pydantic request and response schemas."""

from datetime import datetime
from pydantic import BaseModel, Field


class LinkItem(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    url: str = Field(..., min_length=1, max_length=500)


class ProfileUpdate(BaseModel):
    full_name: str = ""
    sender_email: str = ""
    headline: str = ""
    target_roles: str = ""
    opportunity_type: str = "internship"
    preferred_locations: str = ""
    availability: str = ""
    bio_summary: str = ""
    default_links: list[LinkItem] = []


class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    domain: str = ""
    industry: str = "Technology"
    careers_url: str = ""
    accepts_internships: bool = True
    has_open_roles: bool = False
    contact_name: str = ""
    contact_role: str = "Recruiting / Engineering"
    contact_email: str = ""
    notes: str = ""


class OpportunityCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    title: str = Field(..., min_length=1, max_length=250)
    source: str = "manual"
    url: str = ""
    location: str = "Remote"
    is_internship: bool = True
    is_proactive: bool = False
    description: str = ""
    contact_email: str = ""


class DiscoverySearchRequest(BaseModel):
    query: str = "software engineer intern"
    internship_only: bool = True
    include_sources: list[str] = ["remotive", "arbeitnow", "themuse"]
    limit: int = 15


class DraftGenerateRequest(BaseModel):
    opportunity_id: int
    resume_id: int | None = None
    extra_instructions: str = ""


class DraftUpdate(BaseModel):
    to_email: str | None = None
    subject: str | None = None
    body_text: str | None = None
    resume_id: int | None = None
    custom_links: list[LinkItem] | None = None


class DraftSendRequest(BaseModel):
    save_as_gmail_draft: bool = False
    force_bypass_cooldown: bool = False


class FollowupRequest(BaseModel):
    extra_note: str = ""


class SettingsUpdate(BaseModel):
    ai_provider: str | None = None
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    daily_send_limit: int | None = None
    company_cooldown_days: int | None = None
    dry_run_mode: bool | None = None
    gmail_label_sent: str | None = None
    gmail_label_opportunities: str | None = None
