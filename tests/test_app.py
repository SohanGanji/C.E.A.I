"""End-to-end tests for Cold Email AI."""

import io
from fastapi.testclient import TestClient

from app.main import app


def test_health_and_dashboard():
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        dash = client.get("/api/dashboard")
        assert dash.status_code == 200
        data = dash.json()
        assert "opportunities_total" in data
        assert "gmail" in data
        assert data["gmail"]["label_sent"] == "ColdEmail/Sent"
        assert data["gmail"]["label_opportunities"] == "ColdEmail/Opportunities"


def test_resume_upload_matching_and_dry_run_send():
    with TestClient(app) as client:
        # Upload two distinct resumes
        r1 = client.post(
            "/api/resumes",
            data={"title": "Backend Python Resume", "role_tags": "python, fastapi, sql, backend", "is_default": "true"},
            files={"file": ("backend.txt", b"Python FastAPI PostgreSQL backend APIs microservices", "text/plain")},
        )
        assert r1.status_code == 200
        backend_id = r1.json()["id"]

        r2 = client.post(
            "/api/resumes",
            data={"title": "Frontend React Resume", "role_tags": "react, typescript, css, frontend", "is_default": "false"},
            files={"file": ("frontend.txt", b"React TypeScript Next.js CSS UI design systems", "text/plain")},
        )
        assert r2.status_code == 200
        frontend_id = r2.json()["id"]

        # Create a Frontend opportunity -> should auto-pick Frontend React Resume
        opp_res = client.post(
            "/api/opportunities",
            json={
                "company_name": "DesignCo",
                "title": "Frontend React Engineering Intern",
                "contact_email": "hiring@designco.example.com",
                "description": "Looking for a React TypeScript UI intern.",
                "is_internship": True,
            },
        )
        assert opp_res.status_code == 200
        opp = opp_res.json()
        assert opp["recommended_resume_id"] == frontend_id
        assert opp["match_score"] > 50

        # Generate draft
        draft_res = client.post("/api/drafts/generate", json={"opportunity_id": opp["id"]})
        assert draft_res.status_code == 200
        draft = draft_res.json()
        assert draft["resume_id"] == frontend_id

        # Edit draft & add custom link
        patch_res = client.patch(
            f"/api/drafts/{draft['id']}",
            json={
                "custom_links": [{"label": "Portfolio", "url": "https://example.dev"}],
                "resume_id": backend_id,
            },
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["resume_id"] == backend_id

        # Send in Dry-Run mode
        send_res = client.post(f"/api/drafts/{draft['id']}/send", json={"save_as_gmail_draft": False})
        assert send_res.status_code == 200
        assert send_res.json()["ok"] is True

        # Second send to same company should trigger cooldown guardrail
        draft2 = client.post("/api/drafts/generate", json={"opportunity_id": opp["id"]}).json()
        send2 = client.post(f"/api/drafts/{draft2['id']}/send", json={"save_as_gmail_draft": False}).json()
        assert send2["ok"] is False
        assert "Cooldown active" in send2["message"]


def test_proactive_company_csv_and_inbox_triage():
    with TestClient(app) as client:
        csv_content = (
            "name,domain,industry,careers_url,accepts_internships,has_open_roles,contact_email,notes\n"
            "AcmeAI,acme.ai,AI,https://acme.ai/careers,true,false,jobs@acme.ai,Great AI startup\n"
        )
        imp = client.post(
            "/api/companies/import-csv",
            files={"file": ("targets.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
        )
        assert imp.status_code == 200
        assert imp.json()["added"] >= 1

        sim = client.post(
            "/api/inbox/simulate",
            data={
                "from_email": "talent@acme.ai",
                "subject": "Re: Internship Inquiry — Let's schedule an interview",
                "snippet": "Can you share your availability for a quick chat?",
            },
        )
        assert sim.status_code == 200
        assert sim.json()["category"] == "interview"


def test_ui_root_serves_html():
    with TestClient(app) as client:
        r = client.get("/")
        assert r.status_code == 200
        assert "ColdEmail AI" in r.text
