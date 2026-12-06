"""Initial seed data so the app works immediately out of the box."""

import json
from sqlalchemy.orm import Session

from app.models import Company, Opportunity, UserProfile


SEED_COMPANIES = [
    {
        "name": "Vercel",
        "domain": "vercel.com",
        "industry": "Developer Tools / Cloud",
        "careers_url": "https://vercel.com/careers",
        "accepts_internships": True,
        "has_open_roles": False,
        "contact_role": "University & Engineering Recruiting",
        "notes": "Strong frontend/fullstack culture; great for proactive Next.js/DX pitches.",
    },
    {
        "name": "Linear",
        "domain": "linear.app",
        "industry": "Productivity / SaaS",
        "careers_url": "https://linear.app/careers",
        "accepts_internships": True,
        "has_open_roles": False,
        "contact_role": "Engineering Team",
        "notes": "Product-obsessed engineering team; send concise demo links.",
    },
    {
        "name": "Hugging Face",
        "domain": "huggingface.co",
        "industry": "AI / Machine Learning",
        "careers_url": "https://apply.workable.com/huggingface/",
        "accepts_internships": True,
        "has_open_roles": True,
        "contact_role": "ML & Open Source Recruiting",
        "notes": "Welcomes open-source contributors and AI/ML interns year-round.",
    },
    {
        "name": "Supabase",
        "domain": "supabase.com",
        "industry": "Database / Developer Tools",
        "careers_url": "https://supabase.com/careers",
        "accepts_internships": True,
        "has_open_roles": False,
        "contact_role": "Talent / Engineering",
        "notes": "Remote-first Postgres & developer platform.",
    },
    {
        "name": "PostHog",
        "domain": "posthog.com",
        "industry": "Product Analytics",
        "careers_url": "https://posthog.com/careers",
        "accepts_internships": True,
        "has_open_roles": True,
        "contact_role": "People & Engineering",
        "notes": "Transparent startup; appreciates direct, builder-focused cold emails.",
    },
]


def ensure_seed_data(db: Session) -> None:
    """Create default profile and starter companies if the database is empty."""
    profile = db.query(UserProfile).filter(UserProfile.id == 1).first()
    if not profile:
        profile = UserProfile(
            id=1,
            full_name="Your Name",
            headline="Aspiring Software & AI Engineering Intern",
            target_roles="Software Engineering Intern, Backend Intern, AI/ML Intern",
            opportunity_type="internship",
            preferred_locations="Remote, Hybrid",
            availability="Summer 2027 / Immediate",
            bio_summary="I build full-stack web apps and AI automation tools, and love shipping clean, reliable software.",
            default_links_json=json.dumps([
                {"label": "GitHub", "url": "https://github.com/yourusername"},
                {"label": "LinkedIn", "url": "https://linkedin.com/in/yourusername"},
                {"label": "Portfolio", "url": "https://yourportfolio.dev"},
            ]),
        )
        db.add(profile)

    if db.query(Company).count() == 0:
        for item in SEED_COMPANIES:
            company = Company(**item)
            db.add(company)
            db.flush()
            opp = Opportunity(
                company_id=company.id,
                company_name=company.name,
                title=(
                    f"Proactive Internship Inquiry — {company.name}"
                    if not company.has_open_roles
                    else f"Software / Engineering Intern — {company.name}"
                ),
                source="seed_directory",
                url=company.careers_url,
                location="Remote / Hybrid",
                is_internship=True,
                is_proactive=not company.has_open_roles,
                description=company.notes,
                contact_email=company.contact_email,
                status="discovered",
            )
            db.add(opp)

    db.commit()
