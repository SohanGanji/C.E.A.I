# C.E.A.I — Cold Email Automation Intelligence

An open-source, self-hosted cold email & internship/job outreach studio built with **FastAPI**, **SQLite**, **Tailwind CSS**, **Gmail API**, and **Gemini / OpenAI**.

---

## How It Works

1. **Resumes & Role Preferences (`Resumes & Profile`)**
   - Upload **1 to 4+ tailored resumes** (PDF, TXT, or MD) with role tags (e.g., `backend, python, sql` or `frontend, react`).
   - Set your target roles, internship vs. full-time preference, availability, and default links (GitHub, LinkedIn, Portfolio).
2. **Opportunity Discovery & Proactive Companies (`Opportunities` & `Proactive Companies`)**
   - **Open Roles:** Searches public job/internship APIs (**Remotive**, **Arbeitnow**, **The Muse**), generates direct search links for **LinkedIn, Greenhouse, Lever, Ashby, and YC Startups**, and imports any pasted job/careers URL.
   - **Proactive Outreach (No Open Roles Needed):** Add or bulk-import (CSV) internship-friendly companies—even if they don't currently have open listings—and generate tailored cold internship pitches.
3. **Smart Resume Matching & Email Studio (`Email Studio`)**
   - Scores each opportunity against your uploaded resumes, automatically picks the best-matching resume, and drafts a personalized cold email (using **Gemini**, **OpenAI**, or the built-in deterministic template engine).
   - Edit the subject/body, add or remove embedded links, swap the attached resume, and either **Save to Gmail Drafts** or **Send Email Now**.
4. **Gmail Two-Section Sync (`Gmail Two-Sections`)**
   - Automatically creates and syncs two Gmail labels:
     - `ColdEmail/Sent` — tracks all outreach emails you've sent and lets you generate 1-click follow-ups.
     - `ColdEmail/Opportunities` — collects replies to your outreach threads and job alerts, automatically triaged into **Interview**, **Referral**, **Opportunity**, or **Rejection**.
5. **Deliverability & Safety Guardrails**
   - Enforces configurable **Daily Send Limits** (default `30/day`) and **Company Cooldowns** (default `60 days`) so you never double-email the same company or trigger spam flags.
   - Starts in **Dry-Run Mode** so you can test the entire workflow locally before sending real emails.

---

## How to Install & Run

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Git**

### 1. Clone the Repository
```bash
git clone https://github.com/<your-username>/C.E.A.I.git
cd C.E.A.I
```

### 2. Create & Activate a Virtual Environment
```bash
python -m venv .venv
```
- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment
```bash
cp .env.example .env
```
*(Optional)* Edit `.env` to add your `GEMINI_API_KEY` or `OPENAI_API_KEY`, or configure them later in the app's **Settings & Gmail** page.

### 5. Run the App
```bash
python run.py
```
Open **http://127.0.0.1:8000** in your browser.

---

## How to Use

### Step 1: Upload Your Resume(s)
- Go to **Resumes & Profile**. Even **1 resume** works (mark it as Default); you can add 2–3 more tailored versions anytime for automatic role matching.
- Fill in your **Target Role Preferences** and **Default Signature Links**.

### Step 2: Connect AI (Optional)
- Note: A consumer Gemini Pro subscription does not include API billing, but you can get a **free-tier Gemini API key** at [Google AI Studio](https://aistudio.google.com/) and paste it into **Settings & Gmail**.
- Without an API key, C.E.A.I automatically uses its built-in template engine.

### Step 3: Connect Gmail (For Live Sending & Two-Label Sync)
1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create a project.
2. Enable the **Gmail API**.
3. Configure the **OAuth Consent Screen** (External, Testing mode) and add your Gmail address as a **Test User**.
4. Create an **OAuth 2.0 Client ID** (Web application) with Authorized Redirect URI:
   `http://127.0.0.1:8000/api/gmail/callback`
5. Download the JSON file, upload it in **Settings & Gmail** (or save it as `credentials.json` in the project root), click **Connect Gmail Account**, and uncheck **Dry-Run Mode**.

### Step 4: Discover, Draft & Send
- Use **Opportunities** to search or import URLs, or **Proactive Companies** to pitch internship-friendly companies directly.
- Click **Draft Cold Email** → review/edit links and copy in **Email Studio** → click **Send Email Now**.

---

## Running Tests
```bash
pytest -v
```

## Security Note
`.env`, `credentials.json`, `token.json`, `data/`, and `uploads/` are excluded in `.gitignore` so your private API keys, OAuth tokens, and resumes are never committed to Git.
