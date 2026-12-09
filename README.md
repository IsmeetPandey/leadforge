<p align="center">
  <img src="assets/banner.svg" alt="LeadForge — Source-Connected AI Lead Prospecting & Audit Engine" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/IsmeetPandey/leadforge/actions/workflows/ci.yml"><img src="https://github.com/IsmeetPandey/leadforge/actions/workflows/ci.yml/badge.svg" alt="LeadForge CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/core-Python%20stdlib%20only-orange.svg" alt="Python stdlib only">
  <img src="https://img.shields.io/badge/works%20with-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-purple.svg" alt="Multi-Agent Skill">
</p>

**LeadForge** is an open-source, zero-bloat **AI Agent Skill & CLI** for B2B and local business prospecting, multi-page website & ad-spend auditing, deterministic Q-scoring, and turnkey **Google Sheets / Google Drive / Excel CRM** sync.

Install once, paste any Google Sheet / Drive link — or simply say **`create`** — and LeadForge initializes your pipeline, audits live websites (`/contact` + `/about` crawl, TLS check, Meta/Google Ads pixels, WhatsApp widgets, 6 socials), eliminates duplicates, scores every lead `0–100`, generates bespoke pitch hooks, and verifies every synced cell.

---

## Try It in 5 Seconds (No API Keys, No Docker)

```bash
git clone https://github.com/IsmeetPandey/leadforge.git
cd leadforge
python scripts/leadforge.py demo
```

The built-in demo spins up an ephemeral local test fixture, catches a contractor running **Google Ads + Meta Pixel** without an inline quote form or WhatsApp widget, harvests hidden `/contact` email/phone/Instagram details, filters out a placeholder email & WhatsApp-enabled business, generates the outreach hook, and verifies the synced CRM output cleanly.

---

## Why Developers & Agencies Choose LeadForge

| Capability | Docker / Chrome Scrapers | Credit-Based AI Agents | **LeadForge** |
| :--- | :---: | :---: | :---: |
| **Zero Docker / Playwright / DB required?** | No | No | **Yes (Pure Python stdlib core)** |
| **Google Sheets & Drive `.xlsx` live sync** | CSV only | Local DB only | **Yes (5-tab `.xlsx` + CSV + Drive/Sheets)** |
| **TLS/SSL verification + `/contact` deep crawl** | Partial | No | **Yes (checks SSL + `/contact` & `/about`)** |
| **Paid Ad-Bleed & Booking Stack Detection** | Basic `--tech` | No | **Yes (Meta Pixel, Google Ads, GTM, Calendly, Chat)** |
| **Deterministic 0–100 Q-Score + Outreach Hook** | Manual CSV triage | Paid LLM calls | **Built-in (`scorer.py`, 0 API tokens)** |
| **Multi-Agent Support** | Single CLI | Single CLI | **Antigravity · Claude Code · Codex · Cursor** |

---

## 1-Command Install (Agent Skill)

### Windows (PowerShell)
```powershell
git clone https://github.com/IsmeetPandey/leadforge.git
cd leadforge
.\install.ps1
pip install openpyxl   # optional: enables 5-tab .xlsx Excel workbooks
```

### macOS / Linux
```bash
git clone https://github.com/IsmeetPandey/leadforge.git
cd leadforge
chmod +x install.sh && ./install.sh
pip install openpyxl   # optional: enables 5-tab .xlsx Excel workbooks
```

Or install directly via the Skills CLI:
```bash
npx skills add IsmeetPandey/leadforge
```

---

## Prompts to Use Inside Antigravity / Claude Code / Cursor

- **Start fresh from scratch (`create`):**
  > *"Using leadforge, create a new lead pipeline and add 10 verified roofing and plumbing leads in Austin with slow sites or missing WhatsApp under Rep: Alex."*
- **Find highest-converting paid-ad bleeders (`ad-bleed`):**
  > *"Using leadforge, create a pipeline for dental clinics in Miami running Google Ads or Meta Pixel on slow websites with no quote form or WhatsApp."*
- **Connect your existing Google Sheet or Google Drive Excel file:**
  > *"Using leadforge, connect `https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID/edit` and append 25 verified, non-duplicate leads dated today."*
- **Connect a local file:**
  > *"Using leadforge, inspect `./my_leads.xlsx` and add 20 leads without websites (`--profile no-website`)."*

---

## Unified CLI Usage

```bash
# 1. Check health, openpyxl support, and classify/inspect a source
python scripts/leadforge.py status --json --source ./LeadForge_Master.xlsx

# 2. Initialize a new 5-tab CRM workbook (or .csv)
python scripts/leadforge.py init --out LeadForge_Master.xlsx

# 3. Audit live URLs (landing + /contact + SSL + ad pixels + 6 socials + phones + emails)
python scripts/leadforge.py audit https://example-client-1.com https://example-client-2.com

# 4. Run full end-to-end pipeline: audit -> profile filter -> Q-score -> hook -> dedup -> sync -> verify
python scripts/leadforge.py run \
  --target LeadForge_Master.xlsx \
  --candidates candidates.json \
  --audit \
  --profile ad-bleed \
  --rep Alex \
  --export-dir .

# 5. Verify integrity (formulas, zero blanks, zero duplicates, zero banned placeholders)
python scripts/leadforge.py verify --target LeadForge_Master.xlsx --min-rows 10
```

### Prospecting Profiles (`--profile`)
- `all`: All qualified leads passing hard contact, rating (`>= 4.1`), and audit gates.
- `ad-bleed`: Businesses running **Meta Pixel / Google Ads** on sites with missing forms, missing WhatsApp, invalid SSL, or `>= 2.2s` latency.
- `no-whatsapp`: Verified businesses lacking instant WhatsApp lead intake.
- `no-website`: Established offline/directory-only businesses (`NO INDEPENDENT WEBSITE FOUND`) or unreachable sites.
- `tech-gaps`: Sites failing mobile viewport, missing forms, non-HTTPS/bad SSL, or `>= 2.2s` response time.

---

## Architecture

```text
leadforge/
├── SKILL.md                        # Agent skill protocol & hard gates
├── AGENTS.md / CLAUDE.md           # Codex, Cursor & Claude Code discovery entrypoints
├── assets/banner.svg               # Repository social/README hero graphic
├── .github/workflows/ci.yml        # Cross-OS Python 3.10/3.12 CI test matrix
├── install.ps1 / install.sh        # Idempotent 1-command Antigravity installers
├── templates/
│   ├── pipeline_schema.json        # Configurable 38-col, 5-tab CRM schema & rules
│   └── sample_leads.json           # Verified lead contract fixture
├── scripts/
│   ├── leadforge.py                # Unified CLI (demo, status, init, audit, run, verify)
│   ├── audit_sites.py              # Live multi-page TLS, CMS, contact, social & ad-pixel auditor
│   ├── scorer.py                   # Deterministic Q-Score, profile filter & pitch generator
│   ├── source_connector.py         # Google Sheet/Drive/XLSX/CSV classifier & blacklist builder
│   └── sync_pipeline.py            # Hard-gate validator, 5-tab workbook sync & verifier
└── tests/
    ├── test_skill_purity.py        # Audits SKILL.md CSO compliance & zero leaked secrets
    ├── test_pipeline_e2e.py        # Unit + CLI round-trip verification suite
    └── test_real_scene_benchmark.py# Multi-page HTTP & ad-bleed real-world benchmark suite
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Related Open-Source Skill

- **[ApexEngine](https://github.com/IsmeetPandey/apex-engine)** — Enforces contract TDD, memory distillation, and zero-placeholder production quality gates across lightweight & compact AI coding models.

## License

MIT © 2026 Contributors. See [LICENSE](LICENSE).
