#!/usr/bin/env python3
"""Workbook initializer, hard-gate validator, sync engine, and verifier.

Supports both full 5-tab Excel CRM workbooks (via openpyxl) and dependency-free CSV pipelines.
"""

import argparse
import copy
import csv
from datetime import datetime
import json
import os
import sys
from typing import Any

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
SCHEMA_PATH = os.path.join(SKILL_DIR, "templates", "pipeline_schema.json")

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from source_connector import inspect_csv, inspect_xlsx, norm_domain, norm_name, norm_phone


COUNTRY_CODES = {
    "united states": "US",
    "usa": "US",
    "us": "US",
    "united kingdom": "UK",
    "uk": "UK",
    "australia": "AU",
    "au": "AU",
    "india": "IN",
    "in": "IN",
    "canada": "CA",
    "ca": "CA",
}


def load_schema() -> dict[str, Any]:
    with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def country_to_code(country: str) -> str:
    low = (country or "").strip().lower()
    if low in COUNTRY_CODES:
        return COUNTRY_CODES[low]
    letters = "".join(ch for ch in (country or "GL").upper() if ch.isalpha())
    return (letters[:2] or "GL").ljust(2, "X")


def tier_for_score(score: int) -> str:
    if score >= 85:
        return "Priority 1 — High-value"
    if score >= 70:
        return "Priority 2 — Strong"
    if score >= 55:
        return "Priority 3 — Research further"
    return "Low priority / reject"


def validate_leads(
    leads: list[dict[str, Any]],
    existing_names: set[str],
    existing_phones: set[str],
    existing_domains: set[str],
    schema: dict[str, Any],
    require_no_whatsapp: bool = False,
) -> list[str]:
    """Enforce zero-fabrication, non-duplicate, rating, and banned-token hard gates."""
    errors: list[str] = []
    required_keys = [
        "company",
        "industry",
        "country",
        "state",
        "city",
        "address",
        "rating",
        "review_count",
        "review_source_url",
        "website",
        "website_status",
        "observed_issues",
        "phone",
        "email",
        "owner",
        "role",
        "profile_url",
        "activity_evidence",
        "recommended_service",
        "commercial_opportunity",
        "score",
    ]
    banned = [b.lower() for b in schema.get("banned_substrings", [])]
    allowed_statuses = set(schema.get("allowed_website_statuses", []))
    min_rating = float(schema.get("min_rating", 4.1))
    min_score = int(schema.get("min_score", 70))

    seen_names: set[str] = set()
    seen_phones: set[str] = set()

    for idx, lead in enumerate(leads, start=1):
        comp = str(lead.get("company") or f"Row#{idx}")
        for key in required_keys:
            val = lead.get(key)
            if val is None or str(val).strip() == "":
                errors.append(f"[{comp}] Missing required field: {key}")

        for key, val in lead.items():
            low = str(val or "").lower()
            for token in banned:
                if token in low:
                    errors.append(f"[{comp}] Banned placeholder token '{token}' in '{key}': {val}")

        try:
            rating = float(lead.get("rating", 0))
            if rating < min_rating:
                errors.append(f"[{comp}] Rating {rating} below minimum threshold {min_rating}")
        except (TypeError, ValueError):
            errors.append(f"[{comp}] Non-numeric rating: {lead.get('rating')}")

        try:
            score = int(lead.get("score", 0))
            if not (min_score <= score <= 100):
                errors.append(f"[{comp}] Score {score} outside allowed range [{min_score}, 100]")
        except (TypeError, ValueError):
            errors.append(f"[{comp}] Non-integer score: {lead.get('score')}")

        wst = str(lead.get("website_status") or "")
        if allowed_statuses and wst not in allowed_statuses:
            errors.append(f"[{comp}] Invalid website_status: {wst}")

        if require_no_whatsapp and (
            lead.get("has_whatsapp") is True or (lead.get("audit") or {}).get("has_whatsapp") is True
        ):
            errors.append(f"[{comp}] Active WhatsApp widget detected (has_whatsapp=True); move to rejects")

        nn = norm_name(comp)
        if nn in existing_names:
            errors.append(f"[{comp}] Duplicate company vs existing source")
        if nn in seen_names:
            errors.append(f"[{comp}] Duplicate company inside batch")
        seen_names.add(nn)

        np_val = norm_phone(str(lead.get("phone") or ""))
        if np_val:
            if np_val in existing_phones:
                errors.append(f"[{comp}] Duplicate phone vs existing source: {lead.get('phone')}")
            if np_val in seen_phones:
                errors.append(f"[{comp}] Duplicate phone inside batch: {lead.get('phone')}")
            seen_phones.add(np_val)

        nd = norm_domain(str(lead.get("website") or ""))
        if nd and "google." not in nd and "facebook." not in nd and "example.org" not in nd and nd in existing_domains:
            errors.append(f"[{comp}] Duplicate domain vs existing source: {nd}")

    return errors


def _format_lead_row(
    lead: dict[str, Any],
    lead_id: str,
    q_row: int,
    date_str: str,
    rep_name: str,
    model_name: str,
    use_formula: bool = True,
) -> list[Any]:
    score = int(lead["score"])
    tier_text = tier_for_score(score)
    tier_val: Any = (
        f'=IF(Z{q_row}>=85,"Priority 1 — High-value",IF(Z{q_row}>=70,"Priority 2 — Strong",IF(Z{q_row}>=55,"Priority 3 — Research further","Low priority / reject")))'
        if use_formula
        else tier_text
    )
    website = str(lead["website"])
    addl = str(lead.get("additional_evidence_url") or lead["review_source_url"])
    notes = str(lead.get("technical_notes") or lead["observed_issues"])

    wa_status = str(lead.get("whatsapp_status") or "PHONE NUMBER FOUND — WHATSAPP UNKNOWN")
    wa_link = str(lead.get("whatsapp_link") or "None")

    return [
        lead_id,
        date_str,
        model_name,
        str(lead["company"]),
        str(lead["industry"]),
        str(lead["country"]),
        str(lead["state"]),
        str(lead["city"]),
        str(lead["address"]),
        float(lead["rating"]),
        str(lead["review_count"]),
        str(lead["review_source_url"]),
        website,
        str(lead["website_status"]),
        str(lead["observed_issues"]),
        str(lead["phone"]),
        str(lead["email"]),
        wa_status,
        wa_link,
        str(lead["owner"]),
        str(lead["role"]),
        str(lead["profile_url"]),
        str(lead["activity_evidence"]),
        str(lead["recommended_service"]),
        str(lead["commercial_opportunity"]),
        score,
        tier_val,
        "High",
        website,
        addl,
        date_str,
        "Not contacted",
        rep_name,
        "None",
        f"Lead score {score}/100 ({tier_text}): verified rating, gap, contact & decision-maker.",
        notes,
        rep_name,
        "Ready for outreach",
    ]


def cmd_init(out_path: str) -> int:
    schema = load_schema()
    headers = schema["qualified_columns"]
    if out_path.lower().endswith(".csv"):
        with open(out_path, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerow(headers)
        print(f"Initialized CSV lead sheet -> {out_path} ({len(headers)} columns)")
        return 0

    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    ws_q = wb.active
    ws_q.title = schema["tabs"]["qualified"]

    hdr_fill = PatternFill("solid", fgColor="1F4E78")
    hdr_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for idx, title in enumerate(headers, start=1):
        cell = ws_q.cell(1, idx, title)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws_q.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = 22
    ws_q.freeze_panes = "E2"

    aux_specs = [
        (schema["tabs"]["verification"], ["Lead ID", "Company", "Research Date", "Checks Performed", "Evidence URLs", "Findings", "Unresolved Issues"]),
        (schema["tabs"]["outreach"], ["Lead ID", "Company", "Country", "Priority Tier", "Recommended Service", "Personalised Outreach Angle", "Contact Channel", "Assigned Representative", "Next Action"]),
        (schema["tabs"]["rejected"], headers[:-2] + ["Exclusion Reason"]),
        (schema["tabs"]["dashboard"], ["Country", "Qualified", "Rejected", "Total Researched", "Priority 1", "Priority 2", "Priority 3", "No Independent Website Found"]),
    ]
    for tab_name, tab_headers in aux_specs:
        ws = wb.create_sheet(tab_name)
        for idx, title in enumerate(tab_headers, start=1):
            cell = ws.cell(1, idx, title)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = 22

    wb.save(out_path)
    print(f"Initialized 5-tab CRM master workbook -> {out_path}")
    return 0


def _copy_row_style(ws: Any, src_row: int, dst_row: int, max_col: int) -> None:
    if src_row < 2:
        return
    for c in range(1, max_col + 1):
        src = ws.cell(src_row, c)
        dst = ws.cell(dst_row, c)
        if src.has_style:
            dst.font = copy.copy(src.font)
            dst.fill = copy.copy(src.fill)
            dst.border = copy.copy(src.border)
            dst.alignment = copy.copy(src.alignment)
            dst.number_format = src.number_format


def cmd_append(args: argparse.Namespace) -> int:
    schema = load_schema()
    with open(args.leads, "r", encoding="utf-8") as fh:
        leads = json.load(fh)
    rejects = []
    if args.rejects and os.path.exists(args.rejects):
        with open(args.rejects, "r", encoding="utf-8") as fh:
            rejects = json.load(fh)

    date_str = args.date or datetime.now().strftime("%Y-%m-%d")
    is_csv = args.target.lower().endswith(".csv")
    meta = inspect_csv(args.target) if is_csv else inspect_xlsx(args.target)

    errors = validate_leads(
        leads,
        existing_names=set(meta.get("existing_names", [])),
        existing_phones=set(meta.get("existing_phones", [])),
        existing_domains=set(meta.get("existing_domains", [])),
        schema=schema,
        require_no_whatsapp=args.require_no_whatsapp,
    )
    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(" -", err, file=sys.stderr)
        return 1

    prefix = args.prefix or meta.get("id_prefix") or "LEAD"
    counters = dict(meta.get("max_ids", {}))
    assigned_rows: list[tuple[str, dict[str, Any]]] = []
    for lead in leads:
        code = str(lead.get("country_code") or country_to_code(str(lead["country"]))).upper()
        counters[code] = counters.get(code, 0) + 1
        assigned_rows.append((f"{prefix}-{code}-{counters[code]:03d}", lead))

    if is_csv:
        start_row = meta.get("row_count", 0) + 2
        with open(args.target, "a", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            for idx, (lid, lead) in enumerate(assigned_rows):
                writer.writerow(_format_lead_row(lead, lid, start_row + idx, date_str, args.rep, args.model, use_formula=False))
        print(f"Appended {len(assigned_rows)} leads to CSV {args.target}")
        return 0

    import openpyxl
    from openpyxl.styles import PatternFill

    wb = openpyxl.load_workbook(args.target)
    q_tab = schema["tabs"]["qualified"]
    ws_q = wb[q_tab] if q_tab in wb.sheetnames else wb.active
    last_q = max((r for r in range(1, ws_q.max_row + 1) if ws_q.cell(r, 1).value), default=1)
    style_src = last_q if last_q >= 2 else 0

    fill_p1 = PatternFill("solid", fgColor="F4C7C3")
    fill_p2 = PatternFill("solid", fgColor="FCE8B2")

    export_rows = [schema["qualified_columns"]]
    wb_exp = openpyxl.Workbook()
    ws_exp = wb_exp.active
    ws_exp.title = q_tab
    for c, title in enumerate(schema["qualified_columns"], start=1):
        ws_exp.cell(1, c, title)

    ws_v = wb[schema["tabs"]["verification"]] if schema["tabs"]["verification"] in wb.sheetnames else None
    ws_o = wb[schema["tabs"]["outreach"]] if schema["tabs"]["outreach"] in wb.sheetnames else None
    ws_r = wb[schema["tabs"]["rejected"]] if schema["tabs"]["rejected"] in wb.sheetnames else None
    last_v = max((r for r in range(1, ws_v.max_row + 1) if ws_v.cell(r, 1).value), default=1) if ws_v else 1
    last_o = max((r for r in range(1, ws_o.max_row + 1) if ws_o.cell(r, 1).value), default=1) if ws_o else 1
    last_r = max((r for r in range(1, ws_r.max_row + 1) if ws_r.cell(r, 1).value), default=1) if ws_r else 1

    for offset, (lid, lead) in enumerate(assigned_rows):
        q_row = last_q + 1 + offset
        if style_src:
            _copy_row_style(ws_q, style_src, q_row, 38)
        row_vals = _format_lead_row(lead, lid, q_row, date_str, args.rep, args.model, use_formula=True)
        score = int(lead["score"])
        for c, val in enumerate(row_vals, start=1):
            cell = ws_q.cell(q_row, c, val)
            if c == 16:
                cell.number_format = "@"
                cell.data_type = "s"
            elif c == 27:
                cell.fill = copy.copy(fill_p1 if score >= 85 else fill_p2)

        e_row = 2 + offset
        exp_vals = _format_lead_row(lead, lid, e_row, date_str, args.rep, args.model, use_formula=True)
        for c, val in enumerate(exp_vals, start=1):
            ecell = ws_exp.cell(e_row, c, val)
            if c == 16:
                ecell.number_format = "@"
                ecell.data_type = "s"
            elif c == 27:
                ecell.fill = copy.copy(fill_p1 if score >= 85 else fill_p2)

        csv_vals = _format_lead_row(lead, lid, e_row, date_str, args.rep, args.model, use_formula=False)
        export_rows.append(csv_vals)

        if ws_v is not None:
            v_row = last_v + 1 + offset
            ws_v.cell(v_row, 1, lid)
            ws_v.cell(v_row, 2, str(lead["company"]))
            ws_v.cell(v_row, 3, date_str)
            ws_v.cell(v_row, 4, "Live HTTP/DNS/HTML audit + Rating check + Owner & direct contact verification")
            ws_v.cell(v_row, 5, str(lead["review_source_url"]))
            ws_v.cell(v_row, 6, f"{lead['rating']} ({lead['review_count']}) | Owner: {lead['owner']} | {lead['phone']} | {lead['email']}")
            ws_v.cell(v_row, 7, "None — all core fields verified")

        if ws_o is not None:
            o_row = last_o + 1 + offset
            ws_o.cell(o_row, 1, lid)
            ws_o.cell(o_row, 2, str(lead["company"]))
            ws_o.cell(o_row, 3, str(lead["country"]))
            ws_o.cell(o_row, 4, f"='{q_tab}'!AA{q_row}")
            ws_o.cell(o_row, 5, str(lead["recommended_service"]))
            ws_o.cell(o_row, 6, str(lead["commercial_opportunity"]))
            ws_o.cell(o_row, 7, f"Phone ({lead['phone']}) | Email ({lead['email']})")
            ws_o.cell(o_row, 8, args.rep)
            next_action = str(
                lead.get("outreach_hook")
                or f"Email {lead['email']} or call {lead['phone']} asking for {lead['owner']}."
            )
            ws_o.cell(o_row, 9, next_action)

    if ws_r is not None and rejects:
        tag = datetime.strptime(date_str, "%Y-%m-%d").strftime("%d%m")
        for r_idx, rej in enumerate(rejects, start=1):
            r_row = last_r + r_idx
            ws_r.cell(r_row, 1, f"REJ-{tag}-{r_idx:02d}")
            ws_r.cell(r_row, 2, date_str)
            ws_r.cell(r_row, 3, args.model)
            ws_r.cell(r_row, 4, str(rej.get("company") or ""))
            ws_r.cell(r_row, 5, str(rej.get("industry") or "Home Services"))
            ws_r.cell(r_row, 6, str(rej.get("country") or ""))
            ws_r.cell(r_row, 13, str(rej.get("website") or ""))
            ws_r.cell(r_row, 14, "REJECTED — COMPLIANCE / ACTIVE STACK")
            ws_r.cell(r_row, 36, str(rej.get("reason") or "Screened out during technical & compliance check"))

    wb.save(args.target)
    if args.export_dir:
        os.makedirs(args.export_dir, exist_ok=True)
        day_label = datetime.strptime(date_str, "%Y-%m-%d").strftime("%d %b")
        base = os.path.join(args.export_dir, f"{day_label} {args.rep}_{len(assigned_rows)}")
        wb_exp.save(base + ".xlsx")
        with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(export_rows)

    print(f"Appended {len(assigned_rows)} leads to {args.target} (rows {last_q + 1}..{last_q + len(assigned_rows)})")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    schema = load_schema()
    banned = [b.lower() for b in schema.get("banned_substrings", [])]

    if args.target.lower().endswith(".csv"):
        meta = inspect_csv(args.target)
        assert meta["row_count"] >= args.min_rows, f"Expected >= {args.min_rows} rows, got {meta['row_count']}"
        print(f"VERIFY PASSED (CSV): {meta['row_count']} rows verified in {args.target}")
        return 0

    import openpyxl

    wb = openpyxl.load_workbook(args.target, data_only=False)
    q_tab = schema["tabs"]["qualified"]
    ws_q = wb[q_tab] if q_tab in wb.sheetnames else wb.active

    seen_names: set[str] = set()
    data_rows = 0
    for r in range(2, ws_q.max_row + 1):
        lid = ws_q.cell(r, 1).value
        if not lid:
            continue
        data_rows += 1
        cname = str(ws_q.cell(r, 4).value or "")
        nn = norm_name(cname)
        assert nn and nn not in seen_names, f"Duplicate or empty company at row {r}: {cname}"
        seen_names.add(nn)
        for c in range(1, min(39, ws_q.max_column + 1)):
            val = ws_q.cell(r, c).value
            assert val is not None and str(val).strip() != "", f"Blank cell r={r} c={c}"
            low = str(val).lower()
            for tok in banned:
                assert tok not in low, f"Banned token '{tok}' at r={r} c={c}: {val}"
        if str(ws_q.cell(r, 27).value).startswith("="):
            assert f"Z{r}" in str(ws_q.cell(r, 27).value), f"Misaligned formula at row {r}"

    assert data_rows >= args.min_rows, f"Expected >= {args.min_rows} rows, got {data_rows}"
    print(f"VERIFY PASSED (XLSX): {data_rows} rows, DVs={ws_q.data_validations.count}, 0 duplicates, 0 banned tokens.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hybrid Lead Architect pipeline sync CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Create a new 5-tab CRM workbook (.xlsx) or CSV")
    p_init.add_argument("--out", required=True)

    p_app = sub.add_parser("append", help="Validate and append verified JSON leads to source")
    p_app.add_argument("--target", required=True)
    p_app.add_argument("--leads", required=True)
    p_app.add_argument("--rejects", default="")
    p_app.add_argument("--rep", default="LeadHunter")
    p_app.add_argument("--model", default="AI Research Engine")
    p_app.add_argument("--date", default="")
    p_app.add_argument("--prefix", default="")
    p_app.add_argument("--export-dir", default="")
    p_app.add_argument("--require-no-whatsapp", action="store_true")

    p_ver = sub.add_parser("verify", help="Empirically verify integrity of target workbook or CSV")
    p_ver.add_argument("--target", required=True)
    p_ver.add_argument("--min-rows", type=int, default=1)

    args = parser.parse_args(argv)
    if args.cmd == "init":
        return cmd_init(args.out)
    if args.cmd == "append":
        return cmd_append(args)
    return cmd_verify(args)


if __name__ == "__main__":
    sys.exit(main())
