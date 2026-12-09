# LeadForge

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)]()
[![Core Engine](https://img.shields.io/badge/core-Python%20stdlib%20only-orange.svg)]()
[![Platform](https://img.shields.io/badge/platform-Antigravity%20%7C%20Claude%20Code%20%7C%20CLI-purple.svg)]()

**LeadForge** (formerly *Hybrid Lead Architect*) is an open-source, zero-bloat **Antigravity Skill & CLI** for B2B and local business prospecting, multi-page website & ad-spend auditing, deterministic lead scoring, and turnkey **Google Sheets / Google Drive / Excel CRM** sync.

Install once, paste any Google Sheet / Drive link — or simply tell Antigravity **`create`** — and LeadForge builds your pipeline end-to-end with verified contacts, live site audits, zero duplicates, and personalized outreach hooks.

---

## Why LeadForge Beats Heavy Scraping Kits

| Capability | Docker / Chrome Scrapers | Credit-Based AI Agents | **LeadForge** |
| :--- | :---: | :---: | :---: |
| **Heavy Docker / Playwright / DB required?** | Yes | Yes | **No (Pure Python stdlib core)** |
| **Direct Google Sheets & Drive `.xlsx` sync** | CSV only | Local DB only | **Yes (5-tab `.xlsx` + CSV + Drive/Sheets)** |
| **TLS/SSL expiry + `/contact` deep crawl** | Partial | No | **Yes (checks SSL + `/contact` & `/about`)** |
| **Paid Ad-Bleed & Booking Stack Detection** | Basic `--tech` | No | **Yes (Meta Pixel, Google Ads, GTM, Calendly, Chat)** |
| **Deterministic 0–100 Q-Score + Pitch Hook** | Manual CSV reading | Paid LLM calls | **Built-in (`scorer.py`, 0 API tokens)** |
| **Cross-batch Phone / Domain Deduplication** | Single export | Single campaign | **Cumulative name, trailing-9 phone & domain guard** |

---

## Quick Start (1-Command Install)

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

---

## Prompts to Use Inside Antigravity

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

### Supported Prospecting Profiles (`--profile`)
- `all`: All qualified leads passing hard contact/reputation/audit gates.
- `ad-bleed`: Businesses running **Meta Pixel / Google Ads** on sites with missing forms, missing WhatsApp, bad SSL, or `>= 2.2s` latency.
- `no-whatsapp`: Verified businesses lacking instant WhatsApp lead intake.
- `no-website`: Established offline/directory-only businesses (`NO INDEPENDENT WEBSITE FOUND`) or dead sites.
- `tech-gaps`: Sites failing mobile viewport, missing forms, non-HTTPS/bad SSL, or `>= 2.2s` response time.

---

## Architecture

```text
leadforge/
├── SKILL.md                        # Antigravity agent skill workflow & hard gates
├── install.ps1 / install.sh        # Idempotent 1-command Antigravity installers
├── templates/
│   ├── pipeline_schema.json        # Configurable 38-col, 5-tab CRM schema & rules
│   └── sample_leads.json           # Verified lead contract fixture
├── scripts/
│   ├── leadforge.py                # Unified CLI (status, init, audit, run, verify)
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

## License

MIT © 2026 Contributors. See [LICENSE](LICENSE).
