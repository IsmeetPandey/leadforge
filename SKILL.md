---
name: leadforge
description: Use when finding, auditing, scoring, or syncing high-ticket B2B or local business leads from scratch ("create") or into a Google Sheet, Google Drive Excel workbook, or local CSV/XLSX pipeline.
---

# LeadForge: Autonomous Source-Connected Lead Prospecting & Audit Engine

Turn Antigravity into a zero-dependency lead discovery, multi-page website & ad-pixel auditor, deterministic Q-Scorer, and CRM sync engine. Connect any Google Sheet, Google Drive Excel workbook, or local file — or simply say **`create`** to initialize a fresh 5-tab CRM tracker and start harvesting leads.

---

## 1. Environment Check & Source Connection (Always Run First)

Run health diagnostics (and classify any link or local file the user gave) before researching:

```bash
python scripts/leadforge.py status --json --source "<USER_LINK_OR_PATH>"
```

### Branch A: User Provided a Google Drive / Google Sheets Link
1. Check `source_parsed.kind` (`gsheet_or_drive_xlsx`, `gdrive_folder`, `gdrive_file`).
2. Check connected plugin credentials via `list_plugin_accounts`.
   - If `gdrive` or `gsheets` is `not connected`, invoke a read command without guessing account overrides so the user receives the native Antigravity sign-in prompt, then wait for reconnection.
   - If multiple accounts exist, confirm which account label owns the file and prefix CLI commands with `AGY_ACCOUNT=<account>`.
3. **Google Drive Excel (`.xlsx`)**:
   - Download locally: `gdrive readonly download <FILE_ID> --out "<workspace>/LeadForge_Master.xlsx"`
   - Inspect blacklist & Lead ID counters: `python scripts/leadforge.py inspect "<workspace>/LeadForge_Master.xlsx" --summary-only`
4. **Native Google Sheets**:
   - Read sheet headers and existing rows via `gsheets` CLI so company names, trailing 9 phone digits, and root domains are deduplicated before sourcing.

### Branch B: User Just Says `"create"` or Provides No Source
Scaffold a 5-tab `.xlsx` master workbook (or pure-stdlib `.csv` when `openpyxl` is absent):
```bash
python scripts/leadforge.py init --out LeadForge_Master.xlsx
```

---

## 2. Single-Pass Intake Check (Skip Fields Already Stated)

If not already provided by the user, ask ONE compact set of defaults before hunting:
- **Location** (Country / Cities, e.g., Austin TX, London, Sydney, Bengaluru)
- **Niche / Verticals** (e.g., Roofing, Plumbing, HVAC, Specialty Clinics, Wedding Venues)
- **Batch Quantity** (default `10` sample batch, or `20` / `50` / `100`)
- **Prospecting Profile (`--profile`)**:
  - `all` (all qualified leads with verified gaps or no website)
  - `ad-bleed` *(highest conversion)*: businesses running **Meta Pixel / Google Ads** on slow, unencrypted, or low-capture sites (`form=False` or `wa=False`)
  - `no-whatsapp`: established businesses lacking instant WhatsApp lead capture
  - `no-website`: directory/social-only businesses (`NO INDEPENDENT WEBSITE FOUND`)
  - `tech-gaps`: slow response (`>= 2.2s`), broken SSL (`ssl_valid=False`), `vp=False`, `form=False`, or HTTP errors
- **Attribution Name (`--rep`)** (e.g., user's first name)

---

## 3. Research & Single-Command Pipeline (`leadforge.py run`)

Research candidates via `search_web` or public directories to gather:
- `company`, `industry`, `country`, `state`, `city`, `address`
- Verified `rating >= 4.1`, `review_count`, and clickable `review_source_url`
- Verified `owner` + `role` (Owner, Founder, Partner, Managing Director, Practice Lead)
- Candidate `website`, `phone`, and public `email` (optional if publicly listed on the site; the deep `/contact` crawler harvests emails, `tel:` phones, and 6 socials automatically)

Write raw candidates to `candidates.json` and execute ONE command to audit live sites (including TLS verification, `/contact` + `/about` subpages, ad-spend pixels, booking tools, and WhatsApp links), score deterministically, filter rejects, append all tabs, and verify:

```bash
python scripts/leadforge.py run \
  --target LeadForge_Master.xlsx \
  --candidates candidates.json \
  --audit \
  --profile ad-bleed \
  --rep "<RepName>" \
  --export-dir "."
```

Never guess technical gaps or WhatsApp status manually — let `leadforge.py run --audit` measure everything empirically and populate `Qualified Leads`, `Verification Log`, `Outreach Planning`, `Rejected & Duplicate Leads`, and `Country Dashboard`.

---

## 4. Q-Score Rubric (0–100, Automated by `scorer.py`)

| Signal | Max Pts | Criteria |
| :--- | :---: | :--- |
| **Critical Site Failure / No Domain / Ad Bleed** | 30 | Unreachable site (`HTTP 500+`), directory-only (`NO INDEPENDENT WEBSITE FOUND`), invalid SSL / `vp=False`, or non-HTTPS paid ad traffic. |
| **Lead Leakage & Speed Deficit** | 25 | Missing `<form>`, missing WhatsApp capture, `>= 2.2s` latency, or paid ads hitting `form=False` / `wa=False`. |
| **Verified Review Velocity** | 20 | `>= 4.7★` with `50+` verified reviews (`>= 4.4★` with `20+` = 16 pts). |
| **Brand / Paid Acquisition Signal** | 15 | Public free webmail (`@gmail`/`@yahoo`, 15 pts) or verified active ad pixels (`Meta Pixel` / `Google Ads`, 10 pts). |
| **Decision-Maker Clarity** | 10 | Verified named Owner / Director + verified physical street address. |

Thresholds: **`>= 85` = Priority 1 — High-value**, **`70–84` = Priority 2 — Strong**, **`< 70` = Rejected**.

---

## 5. Cloud Sync & Mandatory Round-Trip Gate

When updating a Google Drive `.xlsx` workbook or native Google Sheet:
1. Upload updated local file: `gdrive mutate update <FILE_ID> "<workspace>/LeadForge_Master.xlsx"` (or sync rows via `gsheets`).
2. Re-download the uploaded cloud workbook to `verify_live.xlsx` and run:
   ```bash
   python scripts/leadforge.py verify --target verify_live.xlsx --min-rows 10
   ```
3. Delete temporary JSON/verification files once verified (`Exit Code 0`).

---

## 6. Anti-Rationalization Rules

| Rationalization | Required Reality |
| :--- | :--- |
| *"I'll invent an email or mark owner `Not verified`."* | Disqualified by `validate_leads`. Re-research or skip the row. |
| *"I'll judge site speed or WhatsApp from memory."* | Always pass `--audit`; real sites hide links on `/contact` or run Meta/Google Ads pixels. |
| *"I'll append directly without running `inspect`."* | Always inspect the live Sheet/Drive file first so `Lead ID` counters and rows never collide. |
| *"Upload succeeded, so I can report done."* | Always re-download and run `leadforge.py verify` after cloud upload. |
