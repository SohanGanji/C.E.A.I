"""FastAPI application entrypoint and REST API routes for Cold Email AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import BASE_DIR, UPLOADS_DIR, settings
from app.database import SessionLocal, get_db, init_db
from app.models import Company, EmailDraft, InboxItem, Opportunity, Resume, UserProfile
from app.schemas import (
    CompanyCreate,
    DiscoverySearchRequest,
    DraftGenerateRequest,
    DraftSendRequest,
    DraftUpdate,
    FollowupRequest,
    OpportunityCreate,
    ProfileUpdate,
    SettingsUpdate,
)
from app.services.ai_engine import (
    classify_inbox_message,
    generate_cold_email_draft,
    generate_followup_text,
    score_and_pick_resume,
)
from app.services.discovery import discover_opportunities, parse_companies_csv, scrape_job_url
from app.services.gmail_service import (
    finish_gmail_oauth_flow,
    get_gmail_status,
    send_or_draft_email,
    start_gmail_oauth_flow,
    sync_opportunities_inbox,
)
from app.services.resume_parser import extract_resume_text
from app.services.seed_data import ensure_seed_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Cold Email AI", version="1.0.0", lifespan=lifespan)

APP_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


def _serialize_profile(p: UserProfile) -> dict[str, Any]:
    try:
        links = json.loads(p.default_links_json or "[]")
    except Exception:
        links = []
    return {
        "id": p.id,
        "full_name": p.full_name,
        "sender_email": p.sender_email,
        "headline": p.headline,
        "target_roles": p.target_roles,
        "opportunity_type": p.opportunity_type,
        "preferred_locations": p.preferred_locations,
        "availability": p.availability,
        "bio_summary": p.bio_summary,
        "default_links": links,
    }


def _serialize_resume(r: Resume) -> dict[str, Any]:
    return {
        "id": r.id,
        "title": r.title,
        "role_tags": r.role_tags,
        "filename": r.filename,
        "extracted_preview": (r.extracted_text[:280] + "...") if len(r.extracted_text) > 280 else r.extracted_text,
        "is_default": r.is_default,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def _serialize_company(c: Company) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "domain": c.domain,
        "industry": c.industry,
        "careers_url": c.careers_url,
        "accepts_internships": c.accepts_internships,
        "has_open_roles": c.has_open_roles,
        "contact_name": c.contact_name,
        "contact_role": c.contact_role,
        "contact_email": c.contact_email,
        "notes": c.notes,
        "last_contacted_at": c.last_contacted_at.isoformat() if c.last_contacted_at else None,
    }


def _serialize_opportunity(o: Opportunity) -> dict[str, Any]:
    return {
        "id": o.id,
        "company_id": o.company_id,
        "company_name": o.company_name,
        "title": o.title,
        "source": o.source,
        "url": o.url,
        "location": o.location,
        "is_internship": o.is_internship,
        "is_proactive": o.is_proactive,
        "description": o.description,
        "contact_email": o.contact_email,
        "match_score": o.match_score,
        "match_reason": o.match_reason,
        "recommended_resume_id": o.recommended_resume_id,
        "status": o.status,
        "discovered_at": o.discovered_at.isoformat() if o.discovered_at else None,
    }


def _serialize_draft(d: EmailDraft) -> dict[str, Any]:
    try:
        links = json.loads(d.custom_links_json or "[]")
    except Exception:
        links = []
    return {
        "id": d.id,
        "opportunity_id": d.opportunity_id,
        "company_id": d.company_id,
        "resume_id": d.resume_id,
        "to_email": d.to_email,
        "subject": d.subject,
        "body_text": d.body_text,
        "custom_links": links,
        "status": d.status,
        "gmail_message_id": d.gmail_message_id,
        "gmail_thread_id": d.gmail_thread_id,
        "followup_step": d.followup_step,
        "error_message": d.error_message,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "sent_at": d.sent_at.isoformat() if d.sent_at else None,
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = (
        db.query(EmailDraft)
        .filter(EmailDraft.status == "sent", EmailDraft.sent_at >= today_start)
        .count()
    )
    return {
        "opportunities_total": db.query(Opportunity).count(),
        "drafts_ready": db.query(EmailDraft).filter(EmailDraft.status.in_(["draft", "gmail_draft"])).count(),
        "sent_total": db.query(EmailDraft).filter(EmailDraft.status == "sent").count(),
        "sent_today": sent_today,
        "daily_send_limit": settings.daily_send_limit,
        "inbox_unread": db.query(InboxItem).filter(InboxItem.is_read.is_(False)).count(),
        "inbox_total": db.query(InboxItem).count(),
        "resumes_count": db.query(Resume).count(),
        "companies_count": db.query(Company).count(),
        "gmail": get_gmail_status(),
    }


# ---------------- Profile ----------------
@app.get("/api/profile")
def get_profile(db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    if not profile:
        ensure_seed_data(db)
        profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    return _serialize_profile(profile)


@app.put("/api/profile")
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    if not profile:
        profile = UserProfile(id=1)
        db.add(profile)
    profile.full_name = payload.full_name
    profile.sender_email = payload.sender_email
    profile.headline = payload.headline
    profile.target_roles = payload.target_roles
    profile.opportunity_type = payload.opportunity_type
    profile.preferred_locations = payload.preferred_locations
    profile.availability = payload.availability
    profile.bio_summary = payload.bio_summary
    profile.default_links_json = json.dumps([lnk.model_dump() for lnk in payload.default_links])
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile)


# ---------------- Resumes ----------------
@app.get("/api/resumes")
def list_resumes(db: Session = Depends(get_db)):
    rows = db.query(Resume).order_by(Resume.is_default.desc(), Resume.id.asc()).all()
    return [_serialize_resume(r) for r in rows]


@app.post("/api/resumes")
async def upload_resume(
    title: str = Form(...),
    role_tags: str = Form(""),
    is_default: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    safe_name = Path(file.filename or "resume.pdf").name
    dest = UPLOADS_DIR / f"{int(datetime.now().timestamp())}_{safe_name}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    extracted = extract_resume_text(dest)
    if is_default:
        db.query(Resume).update({Resume.is_default: False})

    resume = Resume(
        title=title.strip(),
        role_tags=role_tags.strip(),
        filename=safe_name,
        file_path=str(dest),
        extracted_text=extracted,
        is_default=is_default or (db.query(Resume).count() == 0),
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return _serialize_resume(resume)


@app.patch("/api/resumes/{resume_id}/default")
def set_default_resume(resume_id: int, db: Session = Depends(get_db)):
    res = db.query(Resume).filter(Resume.id == resume_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Resume not found")
    db.query(Resume).update({Resume.is_default: False})
    res.is_default = True
    db.commit()
    return {"ok": True}


@app.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id: int, db: Session = Depends(get_db)):
    res = db.query(Resume).filter(Resume.id == resume_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Resume not found")
    path = Path(res.file_path)
    if path.exists():
        path.unlink(missing_ok=True)
    db.delete(res)
    db.commit()
    return {"ok": True}


# ---------------- Companies (Proactive Internship Targets) ----------------
@app.get("/api/companies")
def list_companies(db: Session = Depends(get_db)):
    rows = db.query(Company).order_by(Company.id.desc()).all()
    return [_serialize_company(c) for c in rows]


@app.post("/api/companies")
def create_company(payload: CompanyCreate, db: Session = Depends(get_db)):
    existing = db.query(Company).filter(Company.name.ilike(payload.name.strip())).first()
    if existing:
        raise HTTPException(status_code=400, detail="Company already exists")
    comp = Company(**payload.model_dump())
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return _serialize_company(comp)


@app.post("/api/companies/import-csv")
async def import_companies_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = (await file.read()).decode("utf-8", errors="ignore")
    parsed = parse_companies_csv(raw)
    added = 0
    for item in parsed:
        if db.query(Company).filter(Company.name.ilike(item["name"])).first():
            continue
        comp = Company(**item)
        db.add(comp)
        db.flush()
        if comp.accepts_internships:
            db.add(
                Opportunity(
                    company_id=comp.id,
                    company_name=comp.name,
                    title=(
                        f"Proactive Internship Inquiry — {comp.name}"
                        if not comp.has_open_roles
                        else f"Internship / Role — {comp.name}"
                    ),
                    source="csv_import",
                    url=comp.careers_url,
                    location="Remote / Hybrid",
                    is_internship=True,
                    is_proactive=not comp.has_open_roles,
                    description=comp.notes,
                    contact_email=comp.contact_email,
                    status="discovered",
                )
            )
        added += 1
    db.commit()
    return {"ok": True, "added": added}


@app.post("/api/companies/{company_id}/create-proactive-opportunity")
def create_proactive_opportunity(company_id: int, db: Session = Depends(get_db)):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    opp = Opportunity(
        company_id=comp.id,
        company_name=comp.name,
        title=f"Proactive Internship Pitch — {comp.name}",
        source="proactive_company",
        url=comp.careers_url,
        location="Remote / Hybrid",
        is_internship=True,
        is_proactive=True,
        description=comp.notes or f"Cold internship outreach to {comp.name} ({comp.industry}).",
        contact_email=comp.contact_email,
        status="discovered",
    )
    resumes = db.query(Resume).all()
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    best_res, score, reason = score_and_pick_resume(opp, resumes, profile)
    opp.recommended_resume_id = best_res.id if best_res else None
    opp.match_score = score
    opp.match_reason = reason
    db.add(opp)
    db.commit()
    db.refresh(opp)
    return _serialize_opportunity(opp)


@app.delete("/api/companies/{company_id}")
def delete_company(company_id: int, db: Session = Depends(get_db)):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    db.delete(comp)
    db.commit()
    return {"ok": True}


# ---------------- Opportunities & Discovery ----------------
@app.get("/api/opportunities")
def list_opportunities(db: Session = Depends(get_db)):
    rows = db.query(Opportunity).order_by(Opportunity.match_score.desc(), Opportunity.id.desc()).all()
    return [_serialize_opportunity(o) for o in rows]


@app.post("/api/opportunities")
def create_opportunity(payload: OpportunityCreate, db: Session = Depends(get_db)):
    comp = db.query(Company).filter(Company.name.ilike(payload.company_name.strip())).first()
    if not comp:
        comp = Company(
            name=payload.company_name.strip(),
            careers_url=payload.url,
            accepts_internships=payload.is_internship,
            has_open_roles=not payload.is_proactive,
            contact_email=payload.contact_email,
        )
        db.add(comp)
        db.flush()

    opp = Opportunity(company_id=comp.id, **payload.model_dump())
    resumes = db.query(Resume).all()
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    best_res, score, reason = score_and_pick_resume(opp, resumes, profile)
    opp.recommended_resume_id = best_res.id if best_res else None
    opp.match_score = score
    opp.match_reason = reason
    db.add(opp)
    db.commit()
    db.refresh(opp)
    return _serialize_opportunity(opp)


@app.post("/api/opportunities/discover")
async def run_discovery(payload: DiscoverySearchRequest, db: Session = Depends(get_db)):
    result = await discover_opportunities(
        query=payload.query,
        internship_only=payload.internship_only,
        sources=payload.include_sources,
        limit=payload.limit,
    )
    resumes = db.query(Resume).all()
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()

    added: list[dict] = []
    for item in result["items"]:
        exists = (
            db.query(Opportunity)
            .filter(
                Opportunity.company_name == item["company_name"],
                Opportunity.title == item["title"],
            )
            .first()
        )
        if exists:
            continue
        comp = db.query(Company).filter(Company.name.ilike(item["company_name"])).first()
        if not comp:
            comp = Company(
                name=item["company_name"],
                careers_url=item.get("url", ""),
                accepts_internships=item.get("is_internship", True),
                has_open_roles=True,
                contact_email=item.get("contact_email", ""),
            )
            db.add(comp)
            db.flush()

        opp = Opportunity(company_id=comp.id, **item)
        best_res, score, reason = score_and_pick_resume(opp, resumes, profile)
        opp.recommended_resume_id = best_res.id if best_res else None
        opp.match_score = score
        opp.match_reason = reason
        db.add(opp)
        db.flush()
        added.append(_serialize_opportunity(opp))

    db.commit()
    return {
        "added_count": len(added),
        "added": added,
        "errors": result["errors"],
        "search_links": result["search_links"],
    }


@app.post("/api/opportunities/import-url")
async def import_url_opportunity(url: str = Form(...), db: Session = Depends(get_db)):
    try:
        scraped = await scrape_job_url(url.strip())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not fetch URL: {exc}") from exc

    comp = db.query(Company).filter(Company.name.ilike(scraped["company_name"])).first()
    if not comp:
        comp = Company(
            name=scraped["company_name"],
            careers_url=scraped["url"],
            accepts_internships=scraped["is_internship"],
            has_open_roles=True,
            contact_email=scraped["contact_email"],
        )
        db.add(comp)
        db.flush()

    opp = Opportunity(company_id=comp.id, **scraped)
    resumes = db.query(Resume).all()
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    best_res, score, reason = score_and_pick_resume(opp, resumes, profile)
    opp.recommended_resume_id = best_res.id if best_res else None
    opp.match_score = score
    opp.match_reason = reason
    db.add(opp)
    db.commit()
    db.refresh(opp)
    return _serialize_opportunity(opp)


@app.post("/api/opportunities/score-all")
def rescore_all_opportunities(db: Session = Depends(get_db)):
    resumes = db.query(Resume).all()
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    opps = db.query(Opportunity).all()
    for opp in opps:
        best_res, score, reason = score_and_pick_resume(opp, resumes, profile)
        opp.recommended_resume_id = best_res.id if best_res else None
        opp.match_score = score
        opp.match_reason = reason
    db.commit()
    return {"ok": True, "updated": len(opps)}


@app.delete("/api/opportunities/{opp_id}")
def delete_opportunity(opp_id: int, db: Session = Depends(get_db)):
    opp = db.query(Opportunity).filter(Opportunity.id == opp_id).first()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    db.delete(opp)
    db.commit()
    return {"ok": True}


# ---------------- Drafts & Cold Email Studio ----------------
@app.get("/api/drafts")
def list_drafts(db: Session = Depends(get_db)):
    rows = db.query(EmailDraft).order_by(EmailDraft.id.desc()).all()
    return [_serialize_draft(d) for d in rows]


@app.post("/api/drafts/generate")
def generate_draft(payload: DraftGenerateRequest, db: Session = Depends(get_db)):
    opp = db.query(Opportunity).filter(Opportunity.id == payload.opportunity_id).first()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    resumes = db.query(Resume).all()
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    generated = generate_cold_email_draft(
        opportunity=opp,
        resumes=resumes,
        profile=profile,
        chosen_resume_id=payload.resume_id or opp.recommended_resume_id,
        extra_instructions=payload.extra_instructions,
    )

    opp.match_score = generated["match_score"]
    opp.match_reason = generated["match_reason"]
    opp.recommended_resume_id = generated["resume_id"]
    if opp.status == "discovered":
        opp.status = "drafted"

    draft = EmailDraft(
        opportunity_id=opp.id,
        company_id=opp.company_id,
        resume_id=generated["resume_id"],
        to_email=opp.contact_email or (opp.company.contact_email if opp.company else ""),
        subject=generated["subject"],
        body_text=generated["body_text"],
        custom_links_json=json.dumps(generated["links"]),
        status="draft",
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft)


@app.patch("/api/drafts/{draft_id}")
def update_draft(draft_id: int, payload: DraftUpdate, db: Session = Depends(get_db)):
    draft = db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")

    if payload.to_email is not None:
        draft.to_email = payload.to_email.strip()
    if payload.subject is not None:
        draft.subject = payload.subject
    if payload.body_text is not None:
        draft.body_text = payload.body_text
    if payload.resume_id is not None:
        draft.resume_id = payload.resume_id
    if payload.custom_links is not None:
        draft.custom_links_json = json.dumps([lnk.model_dump() for lnk in payload.custom_links])

    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft)


@app.post("/api/drafts/{draft_id}/send")
def send_draft(draft_id: int, payload: DraftSendRequest, db: Session = Depends(get_db)):
    draft = db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return send_or_draft_email(
        db=db,
        draft=draft,
        save_as_gmail_draft=payload.save_as_gmail_draft,
        force_bypass_cooldown=payload.force_bypass_cooldown,
    )


@app.post("/api/drafts/{draft_id}/followup")
def create_followup_draft(draft_id: int, payload: FollowupRequest, db: Session = Depends(get_db)):
    orig = db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
    if not orig:
        raise HTTPException(status_code=404, detail="Original email not found")
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    comp_name = orig.opportunity.company_name if orig.opportunity else "your team"
    gen = generate_followup_text(
        original_subject=orig.subject,
        company_name=comp_name,
        candidate_name=profile.full_name if profile else "",
        extra_note=payload.extra_note,
    )
    followup = EmailDraft(
        opportunity_id=orig.opportunity_id,
        company_id=orig.company_id,
        resume_id=orig.resume_id,
        to_email=orig.to_email,
        subject=gen["subject"],
        body_text=gen["body_text"],
        custom_links_json=orig.custom_links_json,
        gmail_thread_id=orig.gmail_thread_id,
        followup_step=orig.followup_step + 1,
        status="draft",
    )
    db.add(followup)
    db.commit()
    db.refresh(followup)
    return _serialize_draft(followup)


@app.delete("/api/drafts/{draft_id}")
def delete_draft(draft_id: int, db: Session = Depends(get_db)):
    draft = db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    db.delete(draft)
    db.commit()
    return {"ok": True}


# ---------------- Gmail Two-Section Sync & Inbox ----------------
@app.get("/api/gmail/status")
def gmail_status():
    return get_gmail_status()


@app.post("/api/gmail/upload-credentials")
async def upload_gmail_credentials(file: UploadFile = File(...)):
    content = await file.read()
    try:
        json.loads(content.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON credentials file") from exc
    dest = BASE_DIR / settings.gmail_credentials_file
    dest.write_bytes(content)
    return {"ok": True}


@app.get("/api/gmail/connect")
def gmail_connect(request: Request):
    redirect_uri = str(request.url_for("gmail_callback"))
    try:
        auth_url = start_gmail_oauth_flow(redirect_uri)
        return {"auth_url": auth_url}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/gmail/callback", name="gmail_callback")
def gmail_callback(request: Request):
    redirect_uri = str(request.url_for("gmail_callback"))
    finish_gmail_oauth_flow(redirect_uri, str(request.url))
    return RedirectResponse(url="/?gmail=connected")


@app.post("/api/gmail/sync-inbox")
def gmail_sync_inbox(db: Session = Depends(get_db)):
    return sync_opportunities_inbox(db)


@app.get("/api/inbox")
def list_inbox(db: Session = Depends(get_db)):
    rows = db.query(InboxItem).order_by(InboxItem.id.desc()).all()
    return [
        {
            "id": i.id,
            "gmail_message_id": i.gmail_message_id,
            "gmail_thread_id": i.gmail_thread_id,
            "from_email": i.from_email,
            "subject": i.subject,
            "snippet": i.snippet,
            "category": i.category,
            "is_read": i.is_read,
            "received_at": i.received_at.isoformat() if i.received_at else None,
        }
        for i in rows
    ]


@app.patch("/api/inbox/{item_id}/read")
def mark_inbox_read(item_id: int, db: Session = Depends(get_db)):
    item = db.query(InboxItem).filter(InboxItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inbox item not found")
    item.is_read = True
    db.commit()
    return {"ok": True}


@app.post("/api/inbox/simulate")
def simulate_inbox_opportunity(
    from_email: str = Form("recruiting@linear.app"),
    subject: str = Form("Re: Internship Inquiry — Software Engineering Intern"),
    snippet: str = Form("Thanks for reaching out! We'd love to schedule a 15-minute intro chat this week."),
    db: Session = Depends(get_db),
):
    """Simulate an incoming email in the Opportunities label for local testing."""
    mid = f"sim-{int(datetime.now().timestamp() * 1000)}"
    item = InboxItem(
        gmail_message_id=mid,
        from_email=from_email,
        subject=subject,
        snippet=snippet,
        category=classify_inbox_message(subject, snippet),
        is_read=False,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"ok": True, "id": item.id, "category": item.category}


# ---------------- Settings ----------------
@app.get("/api/settings")
def get_runtime_settings():
    return {
        "ai_provider": settings.ai_provider,
        "has_gemini_key": bool(settings.gemini_api_key.strip()),
        "has_openai_key": bool(settings.openai_api_key.strip()),
        "daily_send_limit": settings.daily_send_limit,
        "company_cooldown_days": settings.company_cooldown_days,
        "dry_run_mode": settings.dry_run_mode,
        "gmail_label_sent": settings.gmail_label_sent,
        "gmail_label_opportunities": settings.gmail_label_opportunities,
    }


@app.patch("/api/settings")
def update_runtime_settings(payload: SettingsUpdate):
    if payload.ai_provider is not None:
        settings.ai_provider = payload.ai_provider
    if payload.gemini_api_key is not None:
        settings.gemini_api_key = payload.gemini_api_key
    if payload.openai_api_key is not None:
        settings.openai_api_key = payload.openai_api_key
    if payload.daily_send_limit is not None:
        settings.daily_send_limit = max(1, payload.daily_send_limit)
    if payload.company_cooldown_days is not None:
        settings.company_cooldown_days = max(0, payload.company_cooldown_days)
    if payload.dry_run_mode is not None:
        settings.dry_run_mode = payload.dry_run_mode
    if payload.gmail_label_sent is not None:
        settings.gmail_label_sent = payload.gmail_label_sent
    if payload.gmail_label_opportunities is not None:
        settings.gmail_label_opportunities = payload.gmail_label_opportunities
    return get_runtime_settings()
