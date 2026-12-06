"""Gmail OAuth2 integration, two-label sync (Sent & Opportunities), and safe sending guardrails."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import json
import mimetypes
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import BASE_DIR, settings
from app.models import Company, EmailDraft, InboxItem, Resume
from app.services.ai_engine import classify_inbox_message


GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.labels",
]


def _credentials_path() -> Path:
    p = Path(settings.gmail_credentials_file)
    return p if p.is_absolute() else BASE_DIR / p


def _token_path() -> Path:
    p = Path(settings.gmail_token_file)
    return p if p.is_absolute() else BASE_DIR / p


def get_gmail_status() -> dict[str, Any]:
    """Return current Gmail OAuth & dry-run status without throwing."""
    cred_exists = _credentials_path().exists()
    token_exists = _token_path().exists()
    connected = False
    account_email = ""

    if token_exists:
        try:
            service = _get_gmail_service()
            if service:
                profile = service.users().getProfile(userId="me").execute()
                account_email = profile.get("emailAddress", "")
                connected = True
        except Exception:
            connected = False

    return {
        "credentials_uploaded": cred_exists,
        "token_present": token_exists,
        "connected": connected,
        "account_email": account_email,
        "dry_run_mode": settings.dry_run_mode,
        "label_sent": settings.gmail_label_sent,
        "label_opportunities": settings.gmail_label_opportunities,
    }


def _get_gmail_service():
    """Load saved OAuth token, refresh if expired, and return Gmail API service."""
    token_file = _token_path()
    if not token_file.exists():
        return None

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_authorized_user_file(str(token_file), GMAIL_SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_file.write_text(creds.to_json(), encoding="utf-8")

    if not creds or not creds.valid:
        return None
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def start_gmail_oauth_flow(redirect_uri: str) -> str:
    """Create Google OAuth2 authorization URL for web login."""
    cred_file = _credentials_path()
    if not cred_file.exists():
        raise FileNotFoundError("credentials.json not found. Upload your Google OAuth Desktop/Web JSON first.")

    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(str(cred_file), scopes=GMAIL_SCOPES, redirect_uri=redirect_uri)
    auth_url, _ = flow.authorization_url(access_type="offline", include_granted_scopes="true", prompt="consent")
    return auth_url


def finish_gmail_oauth_flow(redirect_uri: str, authorization_response: str) -> str:
    """Exchange OAuth callback code for token.json and ensure two Gmail labels exist."""
    cred_file = _credentials_path()
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(str(cred_file), scopes=GMAIL_SCOPES, redirect_uri=redirect_uri)
    flow.fetch_token(authorization_response=authorization_response)
    creds = flow.credentials
    _token_path().write_text(creds.to_json(), encoding="utf-8")

    service = _get_gmail_service()
    if service:
        ensure_two_gmail_labels(service)
        profile = service.users().getProfile(userId="me").execute()
        return profile.get("emailAddress", "")
    return ""


def ensure_two_gmail_labels(service) -> dict[str, str]:
    """Ensure ColdEmail/Sent and ColdEmail/Opportunities labels exist in Gmail."""
    existing = service.users().labels().list(userId="me").execute().get("labels", [])
    by_name = {lbl["name"]: lbl["id"] for lbl in existing}

    label_ids: dict[str, str] = {}
    for target in (settings.gmail_label_sent, settings.gmail_label_opportunities):
        if target in by_name:
            label_ids[target] = by_name[target]
        else:
            created = (
                service.users()
                .labels()
                .create(
                    userId="me",
                    body={
                        "name": target,
                        "labelListVisibility": "labelShow",
                        "messageListVisibility": "show",
                    },
                )
                .execute()
            )
            label_ids[target] = created["id"]
    return label_ids


def _build_mime_message(
    to_email: str,
    subject: str,
    body_text: str,
    links: list[dict[str, str]] | None = None,
    resume: Resume | None = None,
    thread_id: str = "",
) -> EmailMessage:
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject

    # Append clean links block if not already in body
    full_text = body_text.strip()
    if links:
        missing = [
            f"- {lnk['label']}: {lnk['url']}"
            for lnk in links
            if lnk.get("url") and lnk["url"] not in full_text
        ]
        if missing:
            full_text = f"{full_text}\n\n" + "\n".join(missing)

    msg.set_content(full_text)

    if resume and resume.file_path:
        path = Path(resume.file_path)
        if path.exists():
            ctype, _ = mimetypes.guess_type(str(path))
            maintype, subtype = (ctype or "application/pdf").split("/", 1)
            msg.add_attachment(
                path.read_bytes(),
                maintype=maintype,
                subtype=subtype,
                filename=resume.filename or path.name,
            )

    if thread_id:
        msg["In-Reply-To"] = thread_id
    return msg


def check_send_guardrails(db: Session, draft: EmailDraft, force_bypass_cooldown: bool = False) -> tuple[bool, str]:
    """Enforce daily send limits, recipient presence, and company cooldowns."""
    if not draft.to_email or "@" not in draft.to_email:
        return False, "Recipient email address is required before sending."

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = (
        db.query(EmailDraft)
        .filter(EmailDraft.status == "sent", EmailDraft.sent_at >= today_start)
        .count()
    )
    if sent_today >= settings.daily_send_limit:
        return False, f"Daily send limit reached ({sent_today}/{settings.daily_send_limit})."

    if not force_bypass_cooldown and draft.company_id:
        company = db.query(Company).filter(Company.id == draft.company_id).first()
        if company and company.last_contacted_at:
            last_dt = company.last_contacted_at
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            cutoff = datetime.now(timezone.utc) - timedelta(days=settings.company_cooldown_days)
            if last_dt > cutoff:
                return (
                    False,
                    f"Cooldown active for {company.name} (contacted on {last_dt.date()}). "
                    f"Enable bypass to send anyway.",
                )

    return True, "OK"


def send_or_draft_email(
    db: Session,
    draft: EmailDraft,
    save_as_gmail_draft: bool = False,
    force_bypass_cooldown: bool = False,
) -> dict[str, Any]:
    """Send a cold email (or save as Gmail draft), respecting dry-run and safety guardrails."""
    ok, reason = check_send_guardrails(db, draft, force_bypass_cooldown=force_bypass_cooldown)
    if not ok and not save_as_gmail_draft:
        draft.status = "failed"
        draft.error_message = reason
        db.commit()
        return {"ok": False, "message": reason, "draft_id": draft.id}

    resume = db.query(Resume).filter(Resume.id == draft.resume_id).first() if draft.resume_id else None
    try:
        links = json.loads(draft.custom_links_json or "[]")
    except Exception:
        links = []

    mime_msg = _build_mime_message(
        to_email=draft.to_email,
        subject=draft.subject,
        body_text=draft.body_text,
        links=links,
        resume=resume,
        thread_id=draft.gmail_thread_id,
    )
    raw_b64 = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode("utf-8")

    # Dry-run mode OR Gmail not connected yet -> simulate locally so workflow is 100% testable
    service = None if settings.dry_run_mode else _get_gmail_service()
    if service is None:
        now = datetime.now(timezone.utc)
        draft.status = "gmail_draft" if save_as_gmail_draft else "sent"
        draft.sent_at = None if save_as_gmail_draft else now
        draft.gmail_message_id = draft.gmail_message_id or f"local-msg-{draft.id}-{int(now.timestamp())}"
        draft.gmail_thread_id = draft.gmail_thread_id or f"local-thread-{draft.id}"
        draft.error_message = ""
        if not save_as_gmail_draft and draft.company_id:
            comp = db.query(Company).filter(Company.id == draft.company_id).first()
            if comp:
                comp.last_contacted_at = now
        if not save_as_gmail_draft and draft.opportunity:
            draft.opportunity.status = "sent"
        db.commit()
        mode_note = "Dry-Run Mode" if settings.dry_run_mode else "Local Outbox (Gmail not connected)"
        return {
            "ok": True,
            "mode": mode_note,
            "message": f"Saved locally ({mode_note}) as {draft.status}.",
            "draft_id": draft.id,
        }

    # Live Gmail API execution
    labels = ensure_two_gmail_labels(service)
    if save_as_gmail_draft:
        res = service.users().drafts().create(userId="me", body={"message": {"raw": raw_b64}}).execute()
        draft.status = "gmail_draft"
        draft.gmail_message_id = res.get("id", "")
        draft.error_message = ""
        db.commit()
        return {"ok": True, "mode": "gmail_live", "message": "Saved to Gmail Drafts.", "draft_id": draft.id}

    body: dict[str, Any] = {"raw": raw_b64}
    if draft.gmail_thread_id:
        body["threadId"] = draft.gmail_thread_id

    sent_msg = service.users().messages().send(userId="me", body=body).execute()
    msg_id = sent_msg.get("id", "")
    thread_id = sent_msg.get("threadId", "")

    sent_label_id = labels.get(settings.gmail_label_sent)
    if msg_id and sent_label_id:
        service.users().messages().modify(
            userId="me",
            id=msg_id,
            body={"addLabelIds": [sent_label_id]},
        ).execute()

    now = datetime.now(timezone.utc)
    draft.status = "sent"
    draft.sent_at = now
    draft.gmail_message_id = msg_id
    draft.gmail_thread_id = thread_id
    draft.error_message = ""
    if draft.company_id:
        comp = db.query(Company).filter(Company.id == draft.company_id).first()
        if comp:
            comp.last_contacted_at = now
    if draft.opportunity:
        draft.opportunity.status = "sent"
    db.commit()
    return {
        "ok": True,
        "mode": "gmail_live",
        "message": f"Sent via Gmail and labeled '{settings.gmail_label_sent}'.",
        "draft_id": draft.id,
    }


def sync_opportunities_inbox(db: Session, max_results: int = 25) -> dict[str, Any]:
    """Sync messages from Gmail's ColdEmail/Opportunities label + replies to sent threads."""
    service = _get_gmail_service()
    if service is None:
        return {
            "ok": True,
            "synced": 0,
            "mode": "local",
            "message": "Gmail not connected; showing locally stored Opportunities inbox.",
        }

    labels = ensure_two_gmail_labels(service)
    opp_label_id = labels.get(settings.gmail_label_opportunities)

    # Also check replies on sent cold-email threads and auto-apply Opportunities label
    sent_threads = {
        d.gmail_thread_id
        for d in db.query(EmailDraft).filter(EmailDraft.status == "sent", EmailDraft.gmail_thread_id != "").all()
    }
    for tid in list(sent_threads)[:20]:
        try:
            thread = service.users().threads().get(userId="me", id=tid, format="metadata").execute()
            msgs = thread.get("messages", [])
            if len(msgs) > 1 and opp_label_id:
                latest_id = msgs[-1]["id"]
                service.users().messages().modify(
                    userId="me",
                    id=latest_id,
                    body={"addLabelIds": [opp_label_id]},
                ).execute()
        except Exception:
            continue

    listed = service.users().messages().list(
        userId="me",
        labelIds=[opp_label_id] if opp_label_id else None,
        q="in:inbox (internship OR interview OR opportunity OR hiring)" if not opp_label_id else None,
        maxResults=max_results,
    ).execute()

    added = 0
    for item in listed.get("messages", []):
        mid = item["id"]
        if db.query(InboxItem).filter(InboxItem.gmail_message_id == mid).first():
            continue
        msg = service.users().messages().get(
            userId="me",
            id=mid,
            format="metadata",
            metadataHeaders=["From", "Subject", "Date"],
        ).execute()
        headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        subject = headers.get("subject", "(No Subject)")
        from_email = headers.get("from", "")
        snippet = msg.get("snippet", "")
        category = classify_inbox_message(subject, snippet)

        db.add(
            InboxItem(
                gmail_message_id=mid,
                gmail_thread_id=msg.get("threadId", ""),
                from_email=from_email,
                subject=subject,
                snippet=snippet,
                category=category,
                is_read=False,
            )
        )
        added += 1

    db.commit()
    return {
        "ok": True,
        "synced": added,
        "mode": "gmail_live",
        "message": f"Synced {added} new item(s) from '{settings.gmail_label_opportunities}'.",
    }
