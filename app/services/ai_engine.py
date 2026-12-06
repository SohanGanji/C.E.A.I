"""AI engine for resume matching, cold email drafting, follow-ups, and inbox triage."""

from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.models import Opportunity, Resume, UserProfile


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9+#]{2,}", (text or "").lower())}


def score_and_pick_resume(
    opportunity: Opportunity,
    resumes: list[Resume],
    profile: UserProfile | None,
) -> tuple[Resume | None, int, str]:
    """Deterministically score an opportunity against 3-4 resumes and return best match."""
    if not resumes:
        return None, 50, "No resumes uploaded yet; upload 3-4 resumes for smart role matching."

    opp_tokens = _tokenize(f"{opportunity.title} {opportunity.description} {opportunity.company_name}")
    pref_tokens = _tokenize(profile.target_roles if profile else "")

    best_resume = resumes[0]
    best_score = -1
    best_overlap: list[str] = []

    for res in resumes:
        res_tokens = _tokenize(f"{res.title} {res.role_tags} {res.extracted_text[:3000]}")
        tag_tokens = _tokenize(f"{res.title} {res.role_tags}")

        overlap_opp = opp_tokens & res_tokens
        overlap_tags = opp_tokens & tag_tokens
        overlap_pref = pref_tokens & res_tokens

        raw = len(overlap_opp) * 4 + len(overlap_tags) * 14 + len(overlap_pref) * 3
        if res.is_default:
            raw += 2
        if raw > best_score:
            best_score = raw
            best_resume = res
            best_overlap = sorted(list(overlap_tags or overlap_opp))[:5]

    normalized_score = min(98, max(42, 45 + best_score))
    if best_overlap:
        reason = f"Selected '{best_resume.title}' based on matching skills/tags: {', '.join(best_overlap)}."
    else:
        reason = f"Selected '{best_resume.title}' as the closest overall fit for {opportunity.title}."
    return best_resume, normalized_score, reason


def _build_links_block(links: list[dict[str, str]]) -> str:
    if not links:
        return ""
    lines = ["Relevant Links:"]
    for item in links:
        label = item.get("label", "").strip()
        url = item.get("url", "").strip()
        if label and url:
            lines.append(f"- {label}: {url}")
    return "\n".join(lines) if len(lines) > 1 else ""


def _fallback_draft(
    opportunity: Opportunity,
    resume: Resume | None,
    profile: UserProfile | None,
    links: list[dict[str, str]],
    extra_instructions: str = "",
) -> dict[str, str]:
    """Reliable zero-dependency template generator when no LLM key is configured."""
    name = (profile.full_name if profile and profile.full_name else "[Your Name]")
    target_roles = (profile.target_roles if profile and profile.target_roles else "Software Engineering")
    availability = (profile.availability if profile and profile.availability else "upcoming internship cycle")
    bio = (profile.bio_summary if profile and profile.bio_summary else "").strip()
    resume_note = f"I've attached my {resume.title} resume for your review." if resume else "I've attached my resume for your review."

    if opportunity.is_proactive:
        subject = f"Internship Inquiry — {target_roles.split(',')[0].strip()} at {opportunity.company_name}"
        intro = (
            f"I've been following {opportunity.company_name}'s work and am very interested in contributing as an intern "
            f"({availability}). Even if you don't have a formal posting open right now, I'd love to be considered for "
            f"any upcoming engineering or product internship opportunities."
        )
    else:
        subject = f"Application / Cold Outreach: {opportunity.title} at {opportunity.company_name}"
        intro = (
            f"I noticed the {opportunity.title} opportunity at {opportunity.company_name} and wanted to reach out directly "
            f"to express my strong interest."
        )

    body_parts = [
        f"Hi {opportunity.company_name} Team,",
        "",
        intro,
    ]
    if bio:
        body_parts.extend(["", bio])
    else:
        body_parts.extend([
            "",
            f"I'm focusing on {target_roles}, and I enjoy building reliable, production-ready software and shipping fast.",
        ])
    if extra_instructions.strip():
        body_parts.extend(["", extra_instructions.strip()])

    body_parts.extend(["", resume_note])

    links_block = _build_links_block(links)
    if links_block:
        body_parts.extend(["", links_block])

    body_parts.extend([
        "",
        "Would you be open to a brief 10-minute chat or pointing me to the right person on the team?",
        "",
        "Best regards,",
        name,
    ])
    return {"subject": subject, "body_text": "\n".join(body_parts)}


def _call_llm_json(prompt: str) -> dict[str, Any] | None:
    """Attempt Gemini or OpenAI JSON generation; return None if unavailable or failed."""
    provider = settings.ai_provider.lower()
    use_gemini = (provider in {"auto", "gemini"}) and bool(settings.gemini_api_key.strip())
    use_openai = (provider in {"auto", "openai"}) and bool(settings.openai_api_key.strip())

    if use_gemini:
        try:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key.strip())
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            return json.loads(resp.text)
        except Exception:
            pass

    if use_openai:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=settings.openai_api_key.strip())
            resp = client.chat.completions.create(
                model=settings.openai_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content or "{}")
        except Exception:
            pass

    return None


def generate_cold_email_draft(
    opportunity: Opportunity,
    resumes: list[Resume],
    profile: UserProfile | None,
    chosen_resume_id: int | None = None,
    extra_instructions: str = "",
) -> dict[str, Any]:
    """Pick the best resume (or use chosen_resume_id) and generate a tailored cold email."""
    if chosen_resume_id:
        chosen = next((r for r in resumes if r.id == chosen_resume_id), None)
        _, score, reason = score_and_pick_resume(opportunity, resumes, profile)
        if chosen:
            reason = f"Manually selected '{chosen.title}'."
    else:
        chosen, score, reason = score_and_pick_resume(opportunity, resumes, profile)

    links: list[dict[str, str]] = []
    if profile and profile.default_links_json:
        try:
            links = json.loads(profile.default_links_json)
        except Exception:
            links = []

    prompt = (
        "You are an expert career coach writing a concise, high-converting cold email (130-180 words).\n"
        f"Candidate Name: {profile.full_name if profile else 'Candidate'}\n"
        f"Target Roles: {profile.target_roles if profile else 'Internship'}\n"
        f"Availability: {profile.availability if profile else 'Flexible'}\n"
        f"Bio: {profile.bio_summary if profile else ''}\n"
        f"Selected Resume: {chosen.title if chosen else 'General Resume'} (Tags: {chosen.role_tags if chosen else ''})\n"
        f"Resume Highlights: {(chosen.extracted_text[:1200] if chosen else '')}\n"
        f"Company: {opportunity.company_name}\n"
        f"Role: {opportunity.title}\n"
        f"Proactive Pitch (no open listing): {opportunity.is_proactive}\n"
        f"Job/Company Context: {opportunity.description[:1000]}\n"
        f"Links to include cleanly: {json.dumps(links)}\n"
        f"Extra user instructions: {extra_instructions}\n"
        "Return strict JSON with keys: subject (string), body_text (string)."
    )

    llm_data = _call_llm_json(prompt)
    if llm_data and llm_data.get("subject") and llm_data.get("body_text"):
        return {
            "subject": str(llm_data["subject"]).strip(),
            "body_text": str(llm_data["body_text"]).strip(),
            "resume_id": chosen.id if chosen else None,
            "match_score": score,
            "match_reason": reason,
            "links": links,
        }

    fallback = _fallback_draft(opportunity, chosen, profile, links, extra_instructions)
    return {
        "subject": fallback["subject"],
        "body_text": fallback["body_text"],
        "resume_id": chosen.id if chosen else None,
        "match_score": score,
        "match_reason": reason,
        "links": links,
    }


def generate_followup_text(original_subject: str, company_name: str, candidate_name: str, extra_note: str = "") -> dict[str, str]:
    """Generate a polite follow-up email for an unanswered cold email."""
    subject = original_subject if original_subject.lower().startswith("re:") else f"Re: {original_subject}"
    note_line = f"\n{extra_note.strip()}\n" if extra_note.strip() else ""
    body = (
        f"Hi {company_name} Team,\n\n"
        f"Just floating this back up in case my previous note got buried. I'm still very excited about the opportunity "
        f"to contribute as an intern/engineer at {company_name}.{note_line}\n"
        f"Happy to share any additional context or hop on a quick 10-minute call.\n\n"
        f"Best,\n{candidate_name or '[Your Name]'}"
    )
    return {"subject": subject, "body_text": body}


def classify_inbox_message(subject: str, snippet: str) -> str:
    """Classify an incoming Gmail Opportunities message into actionable buckets."""
    text = f"{subject} {snippet}".lower()
    if any(w in text for w in ("interview", "schedule a call", "calendly", "chat with you", "assessment", "coding challenge")):
        return "interview"
    if any(w in text for w in ("refer", "forwarded", "cc'ing", "looping in", "connect you with")):
        return "referral"
    if any(w in text for w in ("unfortunately", "not moving forward", "other candidates", "filled the role", "no open")):
        return "rejection"
    return "opportunity"
