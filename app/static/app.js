const state = {
  resumes: [],
  opportunities: [],
  companies: [],
  drafts: [],
  inbox: [],
  activeDraftId: null,
};

function toast(msg) {
  const el = document.createElement("div");
  el.className = "px-4 py-2.5 rounded-md bg-surface-container-high border border-primary/50 text-on-surface font-body text-body-sm shadow-lg";
  el.textContent = msg;
  document.getElementById("toast-container").appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.message || `Request failed (${res.status})`);
  }
  return data;
}

function switchView(name) {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    const active = btn.dataset.view === name;
    btn.classList.toggle("bg-surface-container-high", active);
    btn.classList.toggle("text-on-surface", active);
    btn.classList.toggle("text-on-surface-variant", !active);
    const icon = btn.querySelector(".nav-icon");
    if (icon) icon.classList.toggle("text-primary", active);
  });
  document.querySelectorAll(".view-panel").forEach((v) => {
    v.classList.toggle("active", v.id === `view-${name}`);
  });
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

async function refreshAll() {
  const [dash, resumes, opps, comps, drafts, inbox, profile, rset] = await Promise.all([
    api("/api/dashboard"),
    api("/api/resumes"),
    api("/api/opportunities"),
    api("/api/companies"),
    api("/api/drafts"),
    api("/api/inbox"),
    api("/api/profile"),
    api("/api/settings"),
  ]);

  state.resumes = resumes;
  state.opportunities = opps;
  state.companies = comps;
  state.drafts = drafts;
  state.inbox = inbox;

  renderDashboard(dash, rset);
  renderOpportunities(opps);
  renderCompanies(comps);
  renderDrafts(drafts);
  renderGmailSections(drafts, inbox, dash.gmail);
  renderResumes(resumes);
  renderProfile(profile);
  renderSettings(rset, dash.gmail);
}

function renderDashboard(d, rset) {
  document.getElementById("kpi-opps").textContent = d.opportunities_total;
  document.getElementById("kpi-drafts").textContent = d.drafts_ready;
  document.getElementById("kpi-sent").textContent = d.sent_total;
  document.getElementById("kpi-sent-today").textContent = `${d.sent_today} today`;
  document.getElementById("kpi-inbox").textContent = d.inbox_total;
  document.getElementById("kpi-inbox-unread").textContent = `${d.inbox_unread} unread`;

  document.getElementById("nav-opps-count").textContent = d.opportunities_total;
  document.getElementById("nav-comp-count").textContent = d.companies_count;
  document.getElementById("nav-drafts-count").textContent = d.drafts_ready;
  document.getElementById("nav-inbox-count").textContent = d.inbox_unread;
  document.getElementById("nav-resumes-count").textContent = d.resumes_count;

  document.getElementById("quota-text").textContent = `${d.sent_today} / ${d.daily_send_limit} sent today`;
  const pct = Math.min(100, Math.round((d.sent_today / Math.max(1, d.daily_send_limit)) * 100));
  document.getElementById("quota-bar").style.width = `${pct}%`;

  const gBadge = document.getElementById("sidebar-gmail-badge");
  const gDot = document.getElementById("sidebar-gmail-dot");
  const gText = document.getElementById("sidebar-gmail-text");
  if (d.gmail.connected) {
    gBadge.className = "inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-success-container text-on-success-container";
    gDot.className = "w-1.5 h-1.5 rounded-full bg-success";
    gText.textContent = "Live Gmail Connected";
  } else {
    gBadge.className = "inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-surface-container-high text-on-surface-variant border border-outline-variant";
    gDot.className = "w-1.5 h-1.5 rounded-full bg-warning";
    gText.textContent = "Gmail Not Connected";
  }

  const dryBadge = document.getElementById("sidebar-dryrun-badge");
  dryBadge.classList.toggle("hidden", !d.gmail.dry_run_mode);

  const checklist = [
    { done: d.resumes_count > 0, title: "1. Upload 3–4 Resumes", desc: `${d.resumes_count} resume(s) indexed for smart role matching.`, view: "resumes", cta: "Manage Resumes" },
    { done: d.opportunities_total > 0, title: "2. Discover Opportunities", desc: `${d.opportunities_total} open roles & proactive targets ready.`, view: "opportunities", cta: "Explore" },
    { done: d.drafts_ready > 0 || d.sent_total > 0, title: "3. Draft & Attach Links", desc: `${d.drafts_ready} draft(s) ready in Email Studio.`, view: "studio", cta: "Open Studio" },
    { done: d.gmail.connected && !d.gmail.dry_run_mode, title: "4. Connect Gmail & Send", desc: "Authorize Gmail OAuth2 and switch off Dry-Run Mode.", view: "settings", cta: "Configure" },
  ];
  const doneCount = checklist.filter((c) => c.done).length;
  document.getElementById("checklist-progress").textContent = `${doneCount} / 4 done`;
  document.getElementById("launch-checklist").innerHTML = checklist.map((c) => `
    <div class="flex items-start gap-3 p-3.5 rounded bg-surface-container border ${c.done ? 'border-outline-variant' : 'border-primary/40'}">
      <span class="mt-0.5 w-5 h-5 rounded-sm flex items-center justify-center text-label-sm ${c.done ? 'bg-success-container text-on-success-container' : 'bg-surface-container-high text-on-surface-variant'}">${c.done ? '✓' : '•'}</span>
      <div class="flex-1 flex flex-col gap-0.5">
        <span class="font-title text-title-md text-on-surface">${c.title}</span>
        <span class="font-body text-body-sm text-on-surface-variant">${c.desc}</span>
      </div>
      <button type="button" onclick="switchView('${c.view}')" class="font-label text-label-sm ${c.done ? 'text-success' : 'text-primary hover:underline'} cursor-pointer">${c.done ? 'Complete' : c.cta}</button>
    </div>
  `).join("");

  const aiActive = rset.has_gemini_key ? "Gemini AI" : rset.has_openai_key ? "OpenAI" : "Template Engine";
  document.getElementById("health-gmail-email").textContent = d.gmail.connected ? d.gmail.account_email : "Not connected (Dry-Run ready)";
  document.getElementById("health-ai-engine").textContent = aiActive;
  document.getElementById("health-lbl-sent").textContent = d.gmail.label_sent;
  document.getElementById("health-lbl-opp").textContent = d.gmail.label_opportunities;
  document.getElementById("health-sent-count").textContent = `${d.sent_total} threads`;
  document.getElementById("health-opp-count").textContent = `${d.inbox_total} threads · ${d.inbox_unread} unread`;
}

function resumeNameById(id) {
  const r = state.resumes.find((x) => x.id === id);
  return r ? r.title : "Auto / Default";
}

function initials(name) {
  return String(name || "CO").trim().slice(0, 2).toUpperCase();
}

function renderOpportunities(opps) {
  const el = document.getElementById("opportunities-list");
  if (!opps.length) {
    el.innerHTML = `<div class="col-span-full p-10 rounded-md bg-surface-container-low border border-outline-variant text-center font-body text-body-md text-on-surface-variant">No opportunities yet. Run a search above or import a URL.</div>`;
    return;
  }
  el.innerHTML = opps.map((o) => `
    <article class="h-full p-5 rounded-md bg-surface-container-low border border-outline-variant flex flex-col justify-between gap-4 hover:border-outline transition-colors duration-state-change">
      <header class="flex items-start justify-between gap-3">
        <div class="flex items-center gap-3">
          <div class="w-10 h-10 rounded bg-surface-container-high border border-outline-variant flex items-center justify-center shrink-0">
            <span class="font-title text-title-md text-primary">${escapeHtml(initials(o.company_name))}</span>
          </div>
          <div class="flex flex-col gap-0.5">
            <h2 class="font-title text-title-md text-on-surface">${escapeHtml(o.title)}</h2>
            <p class="font-body text-body-sm text-on-surface-variant">${escapeHtml(o.company_name)} · ${escapeHtml(o.location)}</p>
          </div>
        </div>
        <span class="font-mono text-mono-sm px-2.5 py-1 rounded-full ${o.match_score >= 70 ? 'bg-success-container text-on-success-container' : 'bg-surface-container-high text-on-surface-variant'} tabular-nums shrink-0">${o.match_score || 0}% Match</span>
      </header>

      <div class="flex flex-wrap items-center gap-2">
        <span class="font-label text-label-sm px-2 py-0.5 rounded-sm bg-surface-container-high text-on-surface-variant border border-outline-variant">${escapeHtml(o.source)}</span>
        <span class="font-label text-label-sm px-2 py-0.5 rounded-sm bg-surface-container-high text-primary border border-outline-variant">${escapeHtml(resumeNameById(o.recommended_resume_id))}</span>
        ${o.is_proactive ? '<span class="font-label text-label-sm px-2 py-0.5 rounded-sm bg-warning-container text-on-warning-container">Proactive</span>' : ''}
      </div>

      <footer class="pt-3 border-t border-outline-variant flex items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          ${o.url ? `<a href="${escapeHtml(o.url)}" target="_blank" class="font-label text-label-sm text-on-surface-variant hover:text-on-surface">Open Listing ↗</a>` : ''}
          <button type="button" onclick="deleteOpportunity(${o.id})" class="font-label text-label-sm text-error hover:underline cursor-pointer">Delete</button>
        </div>
        <button type="button" onclick="generateDraft(${o.id})" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-primary-container text-on-primary-container hover:bg-inverse-primary transition-colors duration-state-change cursor-pointer font-label text-label-lg">Draft Cold Email</button>
      </footer>
    </article>
  `).join("");
}

function renderCompanies(comps) {
  const el = document.getElementById("companies-list");
  if (!comps.length) {
    el.innerHTML = `<tr><td colspan="5" class="px-5 py-8 text-center font-body text-body-sm text-on-surface-variant">No companies added yet.</td></tr>`;
    return;
  }
  el.innerHTML = comps.map((c) => `
    <tr class="hover:bg-surface-container transition-colors duration-state-change">
      <td class="px-4 py-3.5">
        <div class="flex flex-col gap-0.5">
          <span class="font-title text-title-md text-on-surface">${escapeHtml(c.name)}</span>
          <span class="font-body text-body-sm text-on-surface-variant">${escapeHtml(c.industry)}</span>
        </div>
      </td>
      <td class="px-4 py-3.5">
        <div class="flex flex-wrap items-center gap-1.5">
          ${c.accepts_internships ? '<span class="font-label text-label-sm px-2 py-0.5 rounded-full bg-success-container text-on-success-container">Accepts Internships</span>' : ''}
          ${c.has_open_roles
            ? '<span class="font-label text-label-sm px-2 py-0.5 rounded-full bg-surface-container-high text-on-surface-variant">Open Roles</span>'
            : '<span class="font-label text-label-sm px-2 py-0.5 rounded-full bg-surface-container-high text-primary border border-outline-variant">No Open Roles (Proactive)</span>'}
        </div>
      </td>
      <td class="px-4 py-3.5">
        <span class="font-mono text-mono-sm text-on-surface">${escapeHtml(c.contact_email || "Not set")}</span>
      </td>
      <td class="px-4 py-3.5">
        <span class="font-mono text-mono-sm ${c.last_contacted_at ? 'text-warning' : 'text-success'} tabular-nums">${c.last_contacted_at ? 'Last: ' + c.last_contacted_at.slice(0, 10) : 'Ready · Never emailed'}</span>
      </td>
      <td class="px-4 py-3.5 text-right">
        <div class="inline-flex items-center gap-2">
          <button type="button" onclick="createProactiveOpp(${c.id})" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-primary-container text-on-primary-container hover:bg-inverse-primary transition-colors duration-state-change cursor-pointer font-label text-label-lg">Create Cold Pitch</button>
          <button type="button" onclick="deleteCompany(${c.id})" class="px-2.5 py-1.5 rounded bg-surface-container-high text-error border border-outline-variant hover:border-error cursor-pointer font-label text-label-sm">Delete</button>
        </div>
      </td>
    </tr>
  `).join("");
}

function renderDrafts(drafts) {
  const queue = document.getElementById("drafts-queue");
  const editable = drafts.filter((d) => d.status !== "sent");
  document.getElementById("queue-count-label").textContent = `${editable.length} pending`;

  if (!editable.length) {
    queue.innerHTML = `<div class="p-6 rounded-md bg-surface-container-low border border-outline-variant text-center font-body text-body-sm text-on-surface-variant">No pending drafts. Generate one from Opportunities.</div>`;
  } else {
    queue.innerHTML = editable.map((d) => {
      const selected = state.activeDraftId === d.id;
      return `
        <div onclick="selectDraft(${d.id})" class="p-4 rounded-md ${selected ? 'bg-surface-container border-primary' : 'bg-surface-container-low border-outline-variant hover:border-outline'} border flex flex-col gap-1.5 cursor-pointer transition-colors duration-state-change">
          <span class="font-title text-title-md text-on-surface">${escapeHtml(d.subject)}</span>
          <span class="font-mono text-mono-sm text-on-surface-variant">${escapeHtml(d.to_email || "Needs recipient email")}</span>
          <div class="flex items-center justify-between gap-2 pt-1">
            <span class="font-label text-label-sm text-primary">${escapeHtml(resumeNameById(d.resume_id))}</span>
            <span class="font-label text-label-sm px-2 py-0.5 rounded-full bg-surface-container-high text-on-surface-variant">${escapeHtml(d.status)}</span>
          </div>
        </div>
      `;
    }).join("");
  }

  const sel = document.getElementById("ed-resume");
  sel.innerHTML = `<option value="">-- No attachment --</option>` + state.resumes.map((r) =>
    `<option value="${r.id}">${escapeHtml(r.title)} (${escapeHtml(r.filename)})</option>`
  ).join("");

  if (state.activeDraftId) {
    const active = drafts.find((d) => d.id === state.activeDraftId);
    if (active) populateEditor(active);
  }
}

function selectDraft(id) {
  state.activeDraftId = id;
  const draft = state.drafts.find((d) => d.id === id);
  if (draft) populateEditor(draft);
  renderDrafts(state.drafts);
}

function populateEditor(d) {
  document.getElementById("editor-empty").classList.add("hidden");
  const form = document.getElementById("draft-editor-form");
  form.classList.remove("hidden");
  form.classList.add("flex");
  document.getElementById("editor-status-tag").textContent = d.status;
  document.getElementById("ed-to").value = d.to_email || "";
  document.getElementById("ed-subject").value = d.subject || "";
  document.getElementById("ed-body").value = d.body_text || "";
  document.getElementById("ed-resume").value = d.resume_id || "";

  const linksContainer = document.getElementById("ed-links-list");
  linksContainer.innerHTML = "";
  (d.custom_links || []).forEach((lnk) => addEditorLinkRow(lnk.label, lnk.url));
}

function addEditorLinkRow(label = "", url = "") {
  const row = document.createElement("div");
  row.className = "flex flex-wrap items-center gap-2 link-row";
  row.innerHTML = `
    <input type="text" class="lnk-label w-36 px-3 py-1.5 rounded bg-surface-container-lowest border border-outline-variant text-mono-sm font-mono text-on-surface focus:border-primary focus:outline-none" placeholder="Label (GitHub)" value="${escapeHtml(label)}" />
    <input type="url" class="lnk-url flex-1 min-w-[180px] px-3 py-1.5 rounded bg-surface-container-lowest border border-outline-variant text-mono-sm font-mono text-on-surface focus:border-primary focus:outline-none" placeholder="https://..." value="${escapeHtml(url)}" />
    <button type="button" class="px-2.5 py-1.5 rounded bg-surface-container-high text-error border border-outline-variant hover:border-error text-label-sm cursor-pointer" onclick="this.parentElement.remove()">Remove</button>
  `;
  document.getElementById("ed-links-list").appendChild(row);
}

function readLinksFrom(containerId) {
  const rows = document.querySelectorAll(`#${containerId} .link-row`);
  const out = [];
  rows.forEach((r) => {
    const label = r.querySelector(".lnk-label").value.trim();
    const url = r.querySelector(".lnk-url").value.trim();
    if (label && url) out.push({ label, url });
  });
  return out;
}

function renderGmailSections(drafts, inbox, gmail) {
  document.getElementById("lbl-sent-name").textContent = gmail.label_sent;
  document.getElementById("lbl-opp-name").textContent = gmail.label_opportunities;

  const sent = drafts.filter((d) => d.status === "sent");
  document.getElementById("sent-section-count").textContent = `${sent.length} sent`;
  const sentEl = document.getElementById("sent-emails-list");
  sentEl.innerHTML = sent.length ? sent.map((d) => `
    <article class="p-4 rounded bg-surface-container border border-outline-variant flex flex-col gap-3">
      <div class="flex items-start justify-between gap-2">
        <div class="flex flex-col gap-0.5">
          <h3 class="font-title text-title-md text-on-surface">${escapeHtml(d.subject)}</h3>
          <span class="font-mono text-mono-sm text-on-surface-variant">${escapeHtml(d.to_email)}</span>
        </div>
        <span class="font-mono text-mono-sm text-on-surface-variant tabular-nums">${(d.sent_at || "").slice(0, 10)}</span>
      </div>
      <div class="flex items-center justify-between gap-2">
        <span class="font-label text-label-sm px-2 py-0.5 rounded-sm bg-surface-container-high text-primary border border-outline-variant">Step ${d.followup_step + 1}</span>
        <button type="button" onclick="createFollowup(${d.id})" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-surface-container-high text-on-surface border border-outline-variant hover:border-primary transition-colors duration-state-change cursor-pointer font-label text-label-sm">Draft Follow-Up</button>
      </div>
    </article>
  `).join("") : `<div class="p-8 text-center font-body text-body-sm text-on-surface-variant">No sent cold emails yet.</div>`;

  document.getElementById("opp-section-count").textContent = `${inbox.length} replies`;
  const inboxEl = document.getElementById("inbox-list");
  inboxEl.innerHTML = inbox.length ? inbox.map((i) => {
    const badgeCls = i.category === "interview"
      ? "bg-success-container text-on-success-container"
      : i.category === "referral"
      ? "bg-secondary-container text-on-secondary-container"
      : i.category === "rejection"
      ? "bg-error-container text-on-error-container"
      : "bg-warning-container text-on-warning-container";
    return `
      <article class="p-4 rounded bg-surface-container border ${i.category === 'interview' ? 'border-success/40' : 'border-outline-variant'} flex flex-col gap-2">
        <div class="flex items-center justify-between gap-2">
          <span class="font-label text-label-sm px-2.5 py-0.5 rounded-full ${badgeCls}">${escapeHtml(i.category)}</span>
          ${!i.is_read ? `<button type="button" onclick="markInboxRead(${i.id})" class="font-label text-label-sm text-primary hover:underline cursor-pointer">Mark Read</button>` : `<span class="font-mono text-mono-sm text-on-surface-variant">Read</span>`}
        </div>
        <h3 class="font-title text-title-md text-on-surface">${escapeHtml(i.subject)}</h3>
        <span class="font-mono text-mono-sm text-on-surface-variant">${escapeHtml(i.from_email)}</span>
        <p class="font-body text-body-sm text-on-surface-variant">${escapeHtml(i.snippet)}</p>
      </article>
    `;
  }).join("") : `<div class="p-8 text-center font-body text-body-sm text-on-surface-variant">No messages synced in Opportunities yet. Click Sync Now or + Test Alert.</div>`;
}

function renderResumes(resumes) {
  const el = document.getElementById("resumes-list");
  el.innerHTML = resumes.length ? resumes.map((r) => `
    <article class="p-4 rounded-md bg-surface-container-low border ${r.is_default ? 'border-primary/50' : 'border-outline-variant'} flex items-center justify-between gap-3">
      <div class="flex flex-col gap-1">
        <span class="font-title text-title-md text-on-surface">${escapeHtml(r.title)}</span>
        <div class="flex flex-wrap items-center gap-2">
          <span class="font-label text-label-sm px-2 py-0.5 rounded-sm bg-surface-container-high text-primary border border-outline-variant">${escapeHtml(r.role_tags || "general")}</span>
          <span class="font-mono text-mono-sm text-on-surface-variant">${escapeHtml(r.filename)}</span>
        </div>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        ${r.is_default
          ? '<span class="font-label text-label-sm text-primary">Default</span>'
          : `<button type="button" onclick="setDefaultResume(${r.id})" class="font-label text-label-sm text-on-surface-variant hover:text-on-surface cursor-pointer">Set Default</button>`}
        <button type="button" onclick="deleteResume(${r.id})" class="font-label text-label-sm text-error hover:underline cursor-pointer">Delete</button>
      </div>
    </article>
  `).join("") : `<div class="col-span-full p-8 rounded-md bg-surface-container-low border border-outline-variant text-center font-body text-body-sm text-on-surface-variant">Upload 3–4 tailored resumes above so the AI can pick the best match per role.</div>`;
}

function renderProfile(p) {
  document.getElementById("prof-name").value = p.full_name || "";
  document.getElementById("prof-roles").value = p.target_roles || "";
  document.getElementById("prof-type").value = p.opportunity_type || "internship";
  document.getElementById("prof-avail").value = p.availability || "";
  document.getElementById("prof-locs").value = p.preferred_locations || "";
  document.getElementById("prof-bio").value = p.bio_summary || "";

  const cont = document.getElementById("prof-links-list");
  cont.innerHTML = "";
  (p.default_links || []).forEach((l) => addProfileLinkRow(l.label, l.url));
}

function addProfileLinkRow(label = "", url = "") {
  const row = document.createElement("div");
  row.className = "flex flex-wrap items-center gap-2 link-row";
  row.innerHTML = `
    <input type="text" class="lnk-label w-36 px-3 py-1.5 rounded bg-surface-container-lowest border border-outline-variant text-mono-sm font-mono text-on-surface focus:border-primary focus:outline-none" placeholder="Label" value="${escapeHtml(label)}" />
    <input type="url" class="lnk-url flex-1 min-w-[180px] px-3 py-1.5 rounded bg-surface-container-lowest border border-outline-variant text-mono-sm font-mono text-on-surface focus:border-primary focus:outline-none" placeholder="https://..." value="${escapeHtml(url)}" />
    <button type="button" class="px-2.5 py-1.5 rounded bg-surface-container-high text-error border border-outline-variant hover:border-error text-label-sm cursor-pointer" onclick="this.parentElement.remove()">Remove</button>
  `;
  document.getElementById("prof-links-list").appendChild(row);
}

function renderSettings(s, g) {
  document.getElementById("set-ai-provider").value = s.ai_provider;
  document.getElementById("set-daily-limit").value = s.daily_send_limit;
  document.getElementById("set-cooldown").value = s.company_cooldown_days;
  document.getElementById("set-dry-run").checked = s.dry_run_mode;

  const pill = document.getElementById("settings-gmail-pill");
  if (g.connected) {
    pill.textContent = "Connected";
    pill.className = "font-label text-label-sm px-2.5 py-0.5 rounded-full bg-success-container text-on-success-container";
  } else {
    pill.textContent = "Not Connected";
    pill.className = "font-label text-label-sm px-2.5 py-0.5 rounded-full bg-surface-container-high text-on-surface-variant";
  }

  const credsEl = document.getElementById("settings-creds-status");
  credsEl.textContent = g.credentials_uploaded ? "Uploaded" : "Missing";
  credsEl.className = `font-mono text-mono-sm ${g.credentials_uploaded ? "text-success" : "text-warning"}`;
  document.getElementById("settings-gmail-account").textContent = g.connected ? g.account_email : "Dry-Run ready";
}

// Event handlers
document.getElementById("discover-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("discover-btn");
  btn.disabled = true;
  try {
    const res = await api("/api/opportunities/discover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: document.getElementById("discover-query").value,
        internship_only: document.getElementById("discover-intern-only").checked,
        limit: 15,
      }),
    });
    const box = document.getElementById("search-links-box");
    box.innerHTML = `<span class="font-label text-label-sm text-on-surface-variant">Direct Search:</span>` + (res.search_links || []).map((l) =>
      `<a href="${escapeHtml(l.url)}" target="_blank" class="px-2.5 py-1 rounded-full bg-surface-container-high text-on-surface border border-primary/40 hover:border-primary font-label text-label-sm">${escapeHtml(l.platform)} ↗</a>`
    ).join("");
    toast(`Discovered ${res.added_count} new opportunity(s).`);
    await refreshAll();
  } catch (err) {
    toast(err.message);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("import-url-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("url", document.getElementById("import-url-input").value);
  try {
    await api("/api/opportunities/import-url", { method: "POST", body: fd });
    document.getElementById("import-url-input").value = "";
    toast("Imported opportunity from URL!");
    await refreshAll();
  } catch (err) {
    toast(err.message);
  }
});

async function rescoreAll() {
  await api("/api/opportunities/score-all", { method: "POST" });
  toast("Re-scored all opportunities against your resumes.");
  await refreshAll();
}

async function generateDraft(oppId) {
  try {
    const draft = await api("/api/drafts/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ opportunity_id: oppId }),
    });
    state.activeDraftId = draft.id;
    await refreshAll();
    selectDraft(draft.id);
    switchView("studio");
    toast("Generated tailored cold email draft!");
  } catch (err) {
    toast(err.message);
  }
}

async function deleteOpportunity(id) {
  await api(`/api/opportunities/${id}`, { method: "DELETE" });
  await refreshAll();
}

document.getElementById("company-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/companies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("comp-name").value,
        domain: document.getElementById("comp-domain").value,
        industry: document.getElementById("comp-industry").value || "Technology",
        careers_url: document.getElementById("comp-careers").value,
        contact_email: document.getElementById("comp-contact-email").value,
        notes: document.getElementById("comp-notes").value,
        accepts_internships: document.getElementById("comp-interns").checked,
        has_open_roles: document.getElementById("comp-open").checked,
      }),
    });
    e.target.reset();
    toast("Company added!");
    await refreshAll();
  } catch (err) {
    toast(err.message);
  }
});

document.getElementById("csv-import-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("file", document.getElementById("csv-file").files[0]);
  try {
    const res = await api("/api/companies/import-csv", { method: "POST", body: fd });
    toast(`Imported ${res.added} companies!`);
    await refreshAll();
  } catch (err) {
    toast(err.message);
  }
});

async function createProactiveOpp(compId) {
  await api(`/api/companies/${compId}/create-proactive-opportunity`, { method: "POST" });
  toast("Created proactive internship pitch in Opportunities!");
  await refreshAll();
  switchView("opportunities");
}

async function deleteCompany(id) {
  await api(`/api/companies/${id}`, { method: "DELETE" });
  await refreshAll();
}

document.getElementById("draft-editor-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.activeDraftId) return;
  const resVal = document.getElementById("ed-resume").value;
  await api(`/api/drafts/${state.activeDraftId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      to_email: document.getElementById("ed-to").value,
      subject: document.getElementById("ed-subject").value,
      body_text: document.getElementById("ed-body").value,
      resume_id: resVal ? Number(resVal) : null,
      custom_links: readLinksFrom("ed-links-list"),
    }),
  });
  toast("Draft saved!");
  await refreshAll();
});

async function sendCurrentDraft(saveAsGmailDraft) {
  if (!state.activeDraftId) return;
  const resVal = document.getElementById("ed-resume").value;
  await api(`/api/drafts/${state.activeDraftId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      to_email: document.getElementById("ed-to").value,
      subject: document.getElementById("ed-subject").value,
      body_text: document.getElementById("ed-body").value,
      resume_id: resVal ? Number(resVal) : null,
      custom_links: readLinksFrom("ed-links-list"),
    }),
  });

  const res = await api(`/api/drafts/${state.activeDraftId}/send`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ save_as_gmail_draft: saveAsGmailDraft }),
  });
  toast(res.message);
  if (res.ok && !saveAsGmailDraft) {
    state.activeDraftId = null;
    document.getElementById("draft-editor-form").classList.add("hidden");
    document.getElementById("editor-empty").classList.remove("hidden");
  }
  await refreshAll();
}

async function createFollowup(draftId) {
  const f = await api(`/api/drafts/${draftId}/followup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ extra_note: "" }),
  });
  state.activeDraftId = f.id;
  await refreshAll();
  selectDraft(f.id);
  switchView("studio");
  toast("Follow-up draft created!");
}

async function syncGmailInbox() {
  const res = await api("/api/gmail/sync-inbox", { method: "POST" });
  toast(res.message);
  await refreshAll();
}

async function simulateInbox() {
  await api("/api/inbox/simulate", { method: "POST" });
  toast("Added test opportunity message to Opportunities Inbox.");
  await refreshAll();
}

async function markInboxRead(id) {
  await api(`/api/inbox/${id}/read`, { method: "PATCH" });
  await refreshAll();
}

document.getElementById("resume-upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("title", document.getElementById("res-title").value);
  fd.append("role_tags", document.getElementById("res-tags").value);
  fd.append("is_default", document.getElementById("res-default").checked ? "true" : "false");
  fd.append("file", document.getElementById("res-file").files[0]);
  await api("/api/resumes", { method: "POST", body: fd });
  e.target.reset();
  toast("Resume uploaded & parsed!");
  await refreshAll();
});

async function setDefaultResume(id) {
  await api(`/api/resumes/${id}/default`, { method: "PATCH" });
  await refreshAll();
}

async function deleteResume(id) {
  await api(`/api/resumes/${id}`, { method: "DELETE" });
  await refreshAll();
}

document.getElementById("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/profile", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      full_name: document.getElementById("prof-name").value,
      target_roles: document.getElementById("prof-roles").value,
      opportunity_type: document.getElementById("prof-type").value,
      availability: document.getElementById("prof-avail").value,
      preferred_locations: document.getElementById("prof-locs").value,
      bio_summary: document.getElementById("prof-bio").value,
      default_links: readLinksFrom("prof-links-list"),
    }),
  });
  toast("Profile & preferences saved!");
  await refreshAll();
});

document.getElementById("creds-upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("file", document.getElementById("creds-file").files[0]);
  try {
    await api("/api/gmail/upload-credentials", { method: "POST", body: fd });
    toast("Uploaded credentials.json!");
    await refreshAll();
  } catch (err) {
    toast(err.message);
  }
});

async function connectGmail() {
  try {
    const res = await api("/api/gmail/connect");
    window.location.href = res.auth_url;
  } catch (err) {
    toast(err.message);
  }
}

document.getElementById("settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    ai_provider: document.getElementById("set-ai-provider").value,
    daily_send_limit: Number(document.getElementById("set-daily-limit").value),
    company_cooldown_days: Number(document.getElementById("set-cooldown").value),
    dry_run_mode: document.getElementById("set-dry-run").checked,
  };
  const gKey = document.getElementById("set-gemini-key").value.trim();
  const oKey = document.getElementById("set-openai-key").value.trim();
  if (gKey) payload.gemini_api_key = gKey;
  if (oKey) payload.openai_api_key = oKey;

  await api("/api/settings", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  toast("Settings saved!");
  await refreshAll();
});

function openManualOppModal() {
  const m = document.getElementById("manual-opp-modal");
  m.classList.remove("hidden");
  m.classList.add("flex");
}
function closeManualOppModal() {
  const m = document.getElementById("manual-opp-modal");
  m.classList.add("hidden");
  m.classList.remove("flex");
}

document.getElementById("manual-opp-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/opportunities", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      company_name: document.getElementById("mo-company").value,
      title: document.getElementById("mo-title").value,
      contact_email: document.getElementById("mo-email").value,
      url: document.getElementById("mo-url").value,
      description: document.getElementById("mo-desc").value,
      is_internship: document.getElementById("mo-intern").checked,
      source: "manual",
    }),
  });
  e.target.reset();
  closeManualOppModal();
  toast("Opportunity added!");
  await refreshAll();
});

function escapeHtml(str) {
  return String(str || "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

refreshAll().catch((err) => toast(err.message));
