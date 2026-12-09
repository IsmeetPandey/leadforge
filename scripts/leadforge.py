#!/usr/bin/env python3
"""LeadForge Unified CLI: health checks, source inspection, live audits, scoring, and CRM sync."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import http.server
import importlib.util
import json
import os
import sys
import tempfile
import threading
from typing import Any

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import audit_sites
import scorer
import source_connector
import sync_pipeline


def cmd_status(args: argparse.Namespace) -> int:
    schema_ok = False
    schema_cols = 0
    try:
        schema = sync_pipeline.load_schema()
        schema_cols = len(schema.get("qualified_columns", []))
        schema_ok = schema_cols == 38
    except Exception:
        schema_ok = False

    has_openpyxl = importlib.util.find_spec("openpyxl") is not None
    report: dict[str, Any] = {
        "ok": schema_ok,
        "skill": "leadforge",
        "python": sys.version.split()[0],
        "openpyxl_installed": has_openpyxl,
        "schema_valid": schema_ok,
        "schema_columns": schema_cols,
        "profiles": list(scorer.PROFILES),
        "cwd_writable": os.access(os.getcwd(), os.W_OK),
    }

    if args.source:
        parsed = source_connector.parse_source_reference(args.source)
        report["source_parsed"] = parsed
        if parsed["kind"] in ("local_csv", "local_xlsx") and os.path.exists(args.source):
            meta = source_connector.inspect_csv(args.source) if parsed["kind"] == "local_csv" else source_connector.inspect_xlsx(args.source)
            report["source_rows"] = meta.get("row_count", 0)
            report["source_max_ids"] = meta.get("max_ids", {})

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"LeadForge Status: {'OK' if report['ok'] else 'ERROR'}")
        print(f"  Python:   {report['python']} (stdlib core ready)")
        print(f"  openpyxl: {'installed (.xlsx 5-tab enabled)' if has_openpyxl else 'missing (CSV mode ready; pip install openpyxl for .xlsx)'}")
        print(f"  Schema:   {'valid' if schema_ok else 'invalid'} ({schema_cols} columns)")
        print(f"  Profiles: {', '.join(scorer.PROFILES)}")
    return 0 if report["ok"] else 1


def _partition_candidates(
    candidates: list[dict[str, Any]],
    existing_names: set[str],
    existing_phones: set[str],
    existing_domains: set[str],
    schema: dict[str, Any],
    profile: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Filter candidates against profile and hard gates without aborting the entire batch."""
    qualified: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    seen_names = set(existing_names)
    seen_phones = set(existing_phones)
    seen_domains = set(existing_domains)

    for raw in candidates:
        enriched = scorer.enrich_candidate(raw)
        ok_profile, profile_reason = scorer.passes_profile(enriched, profile)
        if not ok_profile:
            rej = dict(enriched)
            rej["reason"] = profile_reason
            rejected.append(rej)
            continue

        errs = sync_pipeline.validate_leads(
            [enriched],
            seen_names,
            seen_phones,
            seen_domains,
            schema,
            require_no_whatsapp=(profile == "no-whatsapp"),
        )
        if errs:
            rej = dict(enriched)
            rej["reason"] = "; ".join(errs)
            rejected.append(rej)
            continue

        qualified.append(enriched)
        nn = source_connector.norm_name(str(enriched.get("company") or ""))
        if nn:
            seen_names.add(nn)
        np_val = source_connector.norm_phone(str(enriched.get("phone") or ""))
        if np_val:
            seen_phones.add(np_val)
        nd = source_connector.norm_domain(str(enriched.get("website") or ""))
        if nd and "google." not in nd and "facebook." not in nd and "example.org" not in nd:
            seen_domains.add(nd)

    return qualified, rejected


def cmd_run(args: argparse.Namespace) -> int:
    if not os.path.exists(args.target):
        sync_pipeline.cmd_init(args.target)

    ref = source_connector.parse_source_reference(args.target)
    if ref["kind"] == "local_csv":
        meta = source_connector.inspect_csv(args.target)
    elif ref["kind"] == "local_xlsx":
        meta = source_connector.inspect_xlsx(args.target)
    else:
        print(f"Unsupported --target file type: {args.target}", file=sys.stderr)
        return 2

    with open(args.candidates, "r", encoding="utf-8") as fh:
        candidates = json.load(fh)

    if args.audit:
        deep = not args.no_deep
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            candidates = list(
                pool.map(lambda c: audit_sites.audit_candidate(c, timeout=args.timeout, deep=deep), candidates)
            )

    schema = sync_pipeline.load_schema()
    qualified, rejected = _partition_candidates(
        candidates,
        set(meta.get("existing_names", [])),
        set(meta.get("existing_phones", [])),
        set(meta.get("existing_domains", [])),
        schema,
        args.profile,
    )

    if not qualified:
        print(json.dumps({"added": 0, "rejected": len(rejected), "target": args.target, "reasons": [r.get("reason") for r in rejected]}, indent=2))
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        q_path = os.path.join(tmp, "qualified.json")
        r_path = os.path.join(tmp, "rejected.json")
        with open(q_path, "w", encoding="utf-8") as fh:
            json.dump(qualified, fh, indent=2)
        with open(r_path, "w", encoding="utf-8") as fh:
            json.dump(rejected, fh, indent=2)

        sync_args = [
            "append",
            "--target",
            args.target,
            "--leads",
            q_path,
            "--rejects",
            r_path,
            "--rep",
            args.rep,
            "--model",
            args.model,
        ]
        if args.date:
            sync_args += ["--date", args.date]
        if args.prefix:
            sync_args += ["--prefix", args.prefix]
        if args.export_dir:
            sync_args += ["--export-dir", args.export_dir]
        if args.profile == "no-whatsapp":
            sync_args.append("--require-no-whatsapp")

        rc = sync_pipeline.main(sync_args)
        if rc != 0:
            return rc

    expected_rows = int(meta.get("row_count", 0)) + len(qualified)
    rc_v = sync_pipeline.main(["verify", "--target", args.target, "--min-rows", str(expected_rows)])
    if rc_v != 0:
        return rc_v

    summary = {
        "added": len(qualified),
        "rejected": len(rejected),
        "total_rows": expected_rows,
        "profile": args.profile,
        "target": args.target,
        "verified": True,
    }
    print(json.dumps(summary, indent=2))
    return 0


def cmd_demo() -> int:
    """Run a self-contained 5-second ephemeral local demonstration with zero external network calls."""

    class _DemoHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/roofer":
                body = (
                    "<html><head><meta name='viewport' content='width=device-width'>"
                    "<script src='/wp-content/themes/roofer/app.js'></script>"
                    "<script>gtag('config', 'AW-11223344'); fbq('init', '887766');</script></head>"
                    "<body><h1>Summit Ridge Roofing</h1><a href='/contact'>Contact</a></body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/contact":
                body = (
                    "<html><body>"
                    "<a href='mailto:quotes@summitridge-demo.org'>Email</a>"
                    "<a href='tel:+15125550191'>Call</a>"
                    "<a href='https://instagram.com/summitridgeroof'>IG</a>"
                    "</body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                body = (
                    "<html><body><input placeholder='alex@company.com'/>"
                    "<a href='https://wa.me/15125550100'>WhatsApp</a></body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _DemoHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        candidates = [
            {
                "company": "Summit Ridge Roofing",
                "industry": "Roofing",
                "country": "United States",
                "state": "Texas",
                "city": "Austin",
                "address": "410 Congress Ave, Austin, TX",
                "rating": 4.9,
                "review_count": "240 (Google)",
                "review_source_url": "https://maps.google.com/?q=summit-ridge",
                "website": f"http://127.0.0.1:{port}/roofer",
                "owner": "Jordan Vance",
                "role": "Owner",
                "activity_evidence": "4.9 stars (240 Google reviews)",
            },
            {
                "company": "ChatFlow Plumbing (Already Has WhatsApp)",
                "industry": "Plumbing",
                "country": "United States",
                "state": "Texas",
                "city": "Austin",
                "address": "500 Oak Blvd, Austin, TX",
                "rating": 4.7,
                "review_count": "90 (Google)",
                "review_source_url": "https://maps.google.com/?q=chatflow-plumbing",
                "website": f"http://127.0.0.1:{port}/has-wa",
                "phone": "+1 512-555-0100",
                "email": "help@chatflow-demo.org",
                "owner": "Dana Reed",
                "role": "Founder",
                "activity_evidence": "4.7 stars (90 Google reviews)",
            },
        ]
        print("=" * 72)
        print("            LEADFORGE v2.0 — 5-SECOND LIVE BENCHMARK DEMO")
        print("=" * 72)
        with tempfile.TemporaryDirectory() as tmp:
            ext = ".xlsx" if importlib.util.find_spec("openpyxl") is not None else ".csv"
            target = os.path.join(tmp, f"Demo_Pipeline{ext}")
            cand_file = os.path.join(tmp, "demo_candidates.json")
            with open(cand_file, "w", encoding="utf-8") as fh:
                json.dump(candidates, fh)

            sync_pipeline.cmd_init(target)
            cmd_run(
                argparse.Namespace(
                    target=target,
                    candidates=cand_file,
                    audit=True,
                    no_deep=False,
                    profile="ad-bleed",
                    rep="DemoUser",
                    model="LeadForge Demo Engine",
                    date="",
                    prefix="DEMO",
                    export_dir="",
                    workers=4,
                    timeout=5,
                )
            )
            audited_roofer = scorer.enrich_candidate(audit_sites.audit_candidate(candidates[0], timeout=5, deep=True))
            print("\n[Demo Highlight] Qualified Lead Output:")
            print(f"  Company:      {audited_roofer['company']} (Score: {audited_roofer['score']}/100)")
            print(f"  Deep Harvest: Email={audited_roofer['email']} | Phone={audited_roofer['phone']} | Social={audited_roofer['profile_url']}")
            print(f"  Ad Pixels:    {', '.join(audited_roofer['audit']['ads_pixels'])}")
            print(f"  Service Fit:  {audited_roofer['recommended_service']}")
            print(f"  Outreach:     {audited_roofer['outreach_hook']}")
        return 0
    finally:
        server.shutdown()
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LeadForge unified prospecting, audit, scoring & sync CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_stat = sub.add_parser("status", help="Check environment health, openpyxl status & optional source")
    p_stat.add_argument("--json", action="store_true")
    p_stat.add_argument("--source", default="")

    p_init = sub.add_parser("init", help="Create a new 5-tab .xlsx workbook or .csv lead pipeline")
    p_init.add_argument("--out", required=True)

    p_url = sub.add_parser("parse-url", help="Classify a Google Sheet/Drive URL or local file path")
    p_url.add_argument("source")

    p_ins = sub.add_parser("inspect", help="Inspect a local .xlsx or .csv file and blacklist")
    p_ins.add_argument("path")
    p_ins.add_argument("--summary-only", action="store_true")

    p_aud = sub.add_parser("audit", help="Live-audit URLs or a candidate JSON file")
    p_aud.add_argument("urls", nargs="*")
    p_aud.add_argument("--input", default="")
    p_aud.add_argument("--out", default="")
    p_aud.add_argument("--timeout", type=int, default=6)
    p_aud.add_argument("--workers", type=int, default=10)
    p_aud.add_argument("--no-deep", action="store_true")

    p_run = sub.add_parser("run", help="One-command audit, score, profile filter, append & verify")
    p_run.add_argument("--target", required=True)
    p_run.add_argument("--candidates", required=True)
    p_run.add_argument("--audit", action="store_true")
    p_run.add_argument("--no-deep", action="store_true")
    p_run.add_argument("--profile", default="all", choices=scorer.PROFILES)
    p_run.add_argument("--rep", default="LeadForge")
    p_run.add_argument("--model", default="AI Research Engine")
    p_run.add_argument("--date", default="")
    p_run.add_argument("--prefix", default="")
    p_run.add_argument("--export-dir", default="")
    p_run.add_argument("--workers", type=int, default=10)
    p_run.add_argument("--timeout", type=int, default=6)

    p_ver = sub.add_parser("verify", help="Verify target workbook or CSV integrity")
    p_ver.add_argument("--target", required=True)
    p_ver.add_argument("--min-rows", type=int, default=1)

    sub.add_parser("demo", help="Run an instant zero-setup local benchmark demo")

    args = parser.parse_args(argv)
    if args.cmd == "status":
        return cmd_status(args)
    if args.cmd == "demo":
        return cmd_demo()
    if args.cmd == "init":
        return sync_pipeline.cmd_init(args.out)
    if args.cmd == "parse-url":
        return source_connector.main(["parse-url", args.source])
    if args.cmd == "inspect":
        argv_ins = ["inspect", args.path] + (["--summary-only"] if args.summary_only else [])
        return source_connector.main(argv_ins)
    if args.cmd == "audit":
        if args.input:
            out_path = args.out or "audited_leads.json"
            argv_aud = ["audit", "--input", args.input, "--out", out_path, "--workers", str(args.workers), "--timeout", str(args.timeout)]
            if args.no_deep:
                argv_aud.append("--no-deep")
            return audit_sites.main(argv_aud)
        if args.urls:
            argv_aud = ["check-url", *args.urls, "--timeout", str(args.timeout)]
            if args.no_deep:
                argv_aud.append("--no-deep")
            return audit_sites.main(argv_aud)
        print("Provide --input <json> or URLs to audit.", file=sys.stderr)
        return 2
    if args.cmd == "run":
        return cmd_run(args)
    return sync_pipeline.main(["verify", "--target", args.target, "--min-rows", str(args.min_rows)])


if __name__ == "__main__":
    sys.exit(main())
