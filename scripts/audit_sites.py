#!/usr/bin/env python3
"""Zero-dependency live website, multi-page contact & ad-tech auditor.

Upgrades over basic URL checks:
- Verified TLS/SSL check (`ssl_valid`) with graceful unverified fallback for HTML audit
- Same-origin `/contact` and `/about` crawl when landing page lacks direct contact info
- Noise-free public email, `tel:` phone, and 6-social extractor
- Paid-ad pixel, booking tool, chat widget, and WhatsApp intake detection
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36"

EMAIL_NOISE_SUBSTRINGS = (
    "sentry",
    "wixpress",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".svg",
    ".gif",
    "godaddy",
    "latofonts",
    "astigmatic",
    "mysite.com",
    "indiantypefoundry",
    "press@google.com",
    "noreply@",
    "no-reply@",
    "donotreply@",
)

EMAIL_PLACEHOLDER_DOMAINS = frozenset({
    "example.com",
    "example.org",
    "example.net",
    "company.com",
    "domain.com",
    "yourdomain.com",
    "email.com",
    "test.com",
    "sample.com",
    "website.com",
    "acme.com",
})

SOCIAL_DOMAINS = (
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "google.com/maps",
    "google.co",
    "google.com.au",
    "yelp.com",
    "yell.com",
)

SOCIAL_EXTRACT_PATTERNS = {
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/[A-Za-z0-9_.-]+/?", re.I),
    "facebook": re.compile(r"https?://(?:www\.)?facebook\.com/(?:profile\.php\?id=\d+|[A-Za-z0-9_.-]+/?)", re.I),
    "linkedin": re.compile(r"https?://(?:www\.)?linkedin\.com/(?:company|in)/[A-Za-z0-9_.-]+/?", re.I),
    "youtube": re.compile(r"https?://(?:www\.)?(?:youtube\.com/(?:@|channel/|c/)|youtu\.be/)[A-Za-z0-9_.-]+/?", re.I),
    "tiktok": re.compile(r"https?://(?:www\.)?tiktok\.com/@[A-Za-z0-9_.-]+/?", re.I),
    "x": re.compile(r"https?://(?:www\.)?(?:x\.com|twitter\.com)/[A-Za-z0-9_]{2,30}/?", re.I),
}

CONTACT_HINT_RE = re.compile(r"(?:contact|about|reach|quote|book|team|connect)", re.I)


def fetch_page(url: str, timeout: int = 6, max_bytes: int = 180000) -> dict[str, Any]:
    """Fetch a public URL, checking verified TLS first and falling back gracefully on cert issues."""
    socket.setdefaulttimeout(timeout)
    t0 = time.time()
    is_https = url.lower().startswith("https://")
    ssl_valid: bool | None = True if is_https else None
    ssl_error: str | None = None

    def _open(ctx: ssl.SSLContext | None) -> tuple[int, str, str]:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        )
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read(max_bytes).decode("utf-8", "ignore")
            return resp.status, resp.geturl(), raw

    try:
        status, final_url, html = _open(ssl.create_default_context() if is_https else None)
        return {
            "status": status,
            "final_url": final_url,
            "latency_s": round(time.time() - t0, 2),
            "ssl_valid": ssl_valid,
            "ssl_error": None,
            "error": None,
            "html": html,
        }
    except urllib.error.HTTPError as err:
        return {
            "status": err.code,
            "final_url": url,
            "latency_s": round(time.time() - t0, 2),
            "ssl_valid": ssl_valid,
            "ssl_error": None,
            "error": f"HTTP {err.code}",
            "html": "",
        }
    except urllib.error.URLError as err:
        reason = err.reason
        if isinstance(reason, ssl.SSLError) and is_https:
            ssl_valid = False
            ssl_error = str(reason)[:100]
            try:
                status, final_url, html = _open(ssl._create_unverified_context())
                return {
                    "status": status,
                    "final_url": final_url,
                    "latency_s": round(time.time() - t0, 2),
                    "ssl_valid": False,
                    "ssl_error": ssl_error,
                    "error": None,
                    "html": html,
                }
            except urllib.error.HTTPError as herr:
                return {
                    "status": herr.code,
                    "final_url": url,
                    "latency_s": round(time.time() - t0, 2),
                    "ssl_valid": False,
                    "ssl_error": ssl_error,
                    "error": f"HTTP {herr.code}",
                    "html": "",
                }
            except Exception as exc2:
                return {
                    "status": None,
                    "final_url": url,
                    "latency_s": round(time.time() - t0, 2),
                    "ssl_valid": False,
                    "ssl_error": ssl_error,
                    "error": str(exc2)[:80],
                    "html": "",
                }
        return {
            "status": None,
            "final_url": url,
            "latency_s": round(time.time() - t0, 2),
            "ssl_valid": ssl_valid,
            "ssl_error": ssl_error,
            "error": str(reason or err)[:80],
            "html": "",
        }
    except Exception as exc:
        return {
            "status": None,
            "final_url": url,
            "latency_s": round(time.time() - t0, 2),
            "ssl_valid": ssl_valid,
            "ssl_error": ssl_error,
            "error": str(exc)[:80],
            "html": "",
        }


def detect_cms(html_low: str) -> str:
    """Identify front-end CMS/platform from HTML signatures."""
    if "wp-content" in html_low or "wp-includes" in html_low:
        return "WordPress"
    if "wix.com" in html_low or "wixstatic.com" in html_low:
        return "Wix"
    if "squarespace" in html_low or "sqspcdn" in html_low:
        return "Squarespace"
    if "godaddy" in html_low or "wsimg.com" in html_low:
        return "GoDaddy"
    if "cdn.shopify.com" in html_low:
        return "Shopify"
    if "webflow" in html_low:
        return "Webflow"
    return "Custom"


def extract_clean_emails(html: str) -> list[str]:
    """Extract public business emails while stripping template, asset, and placeholder domains."""
    found = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", html)
    clean: set[str] = set()
    for email in found:
        low = email.lower()
        if len(low) > 80:
            continue
        domain = low.split("@", 1)[1]
        if domain in EMAIL_PLACEHOLDER_DOMAINS:
            continue
        if any(noise in low for noise in EMAIL_NOISE_SUBSTRINGS):
            continue
        clean.add(email)
    return sorted(clean)[:8]


def extract_phones(html: str) -> list[str]:
    """Extract normalized telephone numbers from `tel:` links."""
    found = re.findall(r'href=["\']tel:([^"\']+)["\']', html, re.I)
    clean: set[str] = set()
    for raw in found:
        cleaned = re.sub(r"[^\d+]", "", urllib.parse.unquote(raw).strip())
        digits = re.sub(r"\D", "", cleaned)
        if 7 <= len(digits) <= 15:
            clean.add(cleaned)
    return sorted(clean)[:6]


def extract_socials(html: str) -> dict[str, str]:
    """Extract public social media profile URLs across 6 major platforms."""
    socials: dict[str, str] = {}
    for name, pattern in SOCIAL_EXTRACT_PATTERNS.items():
        for match in pattern.findall(html):
            low = match.lower().rstrip("/")
            if any(skip in low for skip in ("/sharer", "/intent", "/share", "/plugins", "twitter.com/share")):
                continue
            socials[name] = match.rstrip("/")
            break
    return socials


def detect_marketing_tech(html_low: str) -> dict[str, Any]:
    """Detect active ad pixels, analytics, booking widgets, and live chat tools."""
    ads_pixels: list[str] = []
    if "fbq(" in html_low or "fbevents.js" in html_low or "facebook.com/tr" in html_low:
        ads_pixels.append("Meta Pixel")
    if "aw-" in html_low or "googleadservices" in html_low:
        ads_pixels.append("Google Ads")
    if "googletagmanager.com/gtm" in html_low:
        ads_pixels.append("Google Tag Manager")
    if "google-analytics.com" in html_low or re.search(r"['\"]g-[a-z0-9]+['\"]", html_low):
        ads_pixels.append("Google Analytics 4")

    booking_tools: list[str] = []
    for label, marker in (
        ("Calendly", "calendly.com"),
        ("Acuity", "acuityscheduling"),
        ("Fresha", "fresha.com"),
        ("Square Appointments", "squareup.com/appointments"),
        ("Mindbody", "mindbodyonline"),
        ("Setmore", "setmore.com"),
    ):
        if marker in html_low:
            booking_tools.append(label)

    chat_widgets: list[str] = []
    for label, marker in (
        ("Tawk.to", "tawk.to"),
        ("Intercom", "intercom"),
        ("Crisp", "crisp.chat"),
        ("HubSpot Chat", "js.hs-scripts.com"),
        ("LiveChat", "livechatinc.com"),
        ("Zendesk", "zdassets.com"),
    ):
        if marker in html_low:
            chat_widgets.append(label)

    return {
        "ads_pixels": ads_pixels,
        "has_paid_ads": ("Meta Pixel" in ads_pixels or "Google Ads" in ads_pixels),
        "booking_tools": booking_tools,
        "chat_widgets": chat_widgets,
    }


def _find_contact_subpages(base_url: str, html: str, limit: int = 2) -> list[str]:
    """Collect up to `limit` unique same-origin contact/about URLs from anchor tags."""
    parsed_base = urllib.parse.urlparse(base_url)
    base_host = parsed_base.netloc.lower()
    candidates: list[str] = []
    seen = {base_url.rstrip("/")}

    for href in re.findall(r'href=["\']([^"\'#]+)["\']', html, re.I):
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        full = urllib.parse.urljoin(base_url, href)
        p = urllib.parse.urlparse(full)
        if p.scheme not in ("http", "https") or p.netloc.lower() != base_host:
            continue
        if not CONTACT_HINT_RE.search(p.path):
            continue
        norm = full.split("#", 1)[0].rstrip("/")
        if norm not in seen:
            seen.add(norm)
            candidates.append(full.split("#", 1)[0])
        if len(candidates) >= limit:
            break
    return candidates


def _empty_social_audit(url: str, status: int | None, final_url: str, latency_s: float | None, error: str | None) -> dict[str, Any]:
    is_social = not url or any(dom in (url or "").lower() for dom in SOCIAL_DOMAINS)
    return {
        "status": None if is_social else status,
        "final_url": final_url or (url or ""),
        "latency_s": None if is_social else latency_s,
        "ssl_valid": None,
        "ssl_error": None,
        "cms": "Social/Directory Only" if is_social else "Unreachable",
        "has_viewport": None,
        "has_form": None,
        "has_whatsapp": False,
        "whatsapp_url": "",
        "emails": [],
        "phones": [],
        "socials": {},
        "ads_pixels": [],
        "has_paid_ads": False,
        "booking_tools": [],
        "chat_widgets": [],
        "subpages_checked": [],
        "gaps_list": ["no independent domain"] if is_social else [f"unreachable ({error or 'empty response'})"],
        "website_status": "NO INDEPENDENT WEBSITE FOUND" if is_social else "WEBSITE EXISTS — TECHNICAL ISSUE OBSERVED",
        "gap_summary": (
            "No independent domain found (directory/social profile only)."
            if is_social
            else f"Website unreachable on live audit ({error or 'empty response'}, {latency_s}s)."
        ),
        "error": "NO_INDEPENDENT_SITE" if is_social else (error or "EMPTY_RESPONSE"),
    }


def audit_html(
    url: str,
    html: str,
    status: int | None,
    final_url: str,
    latency_s: float,
    error: str | None,
    ssl_valid: bool | None = None,
    ssl_error: str | None = None,
) -> dict[str, Any]:
    """Produce a deterministic technical, contact & ad-tech gap audit record from HTML."""
    low_url = (url or "").lower()
    if not url or any(dom in low_url for dom in SOCIAL_DOMAINS):
        return _empty_social_audit(url, None, url, None, "NO_INDEPENDENT_SITE")

    if error or not html:
        return _empty_social_audit(url, status, final_url, latency_s, error)

    html_low = html.lower()
    cms = detect_cms(html_low)
    has_viewport = "viewport" in html_low
    has_form = "<form" in html_low

    wa_match = re.search(
        r"https?://(?:wa\.me|api\.whatsapp\.com|wa\.link|chat\.whatsapp\.com)/[^\s\"'<>]+",
        html,
        re.I,
    )
    has_whatsapp = bool(
        wa_match
        or re.search(r"(?:wa\.me|api\.whatsapp\.com|whatsapp://|wa\.link|elfsight.*whatsapp|joinchat|chaty)", html, re.I)
    )
    emails = extract_clean_emails(html)
    phones = extract_phones(html)
    socials = extract_socials(html)
    tech = detect_marketing_tech(html_low)

    gaps: list[str] = []
    if ssl_valid is False:
        gaps.append("invalid/expired SSL certificate")
    if not url.lower().startswith("https://") and not final_url.lower().startswith("https://"):
        gaps.append("non-HTTPS default URL")
    if latency_s >= 2.2:
        gaps.append(f"slow response latency ({latency_s}s)")
    if not has_viewport:
        gaps.append("fails mobile-first check (vp=False)")
    if not has_form:
        gaps.append("no inline HTML lead-capture form (form=False)")
    if not has_whatsapp:
        gaps.append("no WhatsApp instant lead capture (wa=False)")
    if tech["has_paid_ads"] and (not has_form or not has_whatsapp):
        gaps.append(f"paid ad spend leaking ({', '.join(tech['ads_pixels'])}) without instant capture")
    if not gaps:
        gaps.append(f"active {cms} stack with static flow (conversion/AI triage opportunity)")

    return {
        "status": status,
        "final_url": final_url,
        "latency_s": latency_s,
        "ssl_valid": ssl_valid,
        "ssl_error": ssl_error,
        "cms": cms,
        "has_viewport": has_viewport,
        "has_form": has_form,
        "has_whatsapp": has_whatsapp,
        "whatsapp_url": wa_match.group(0) if wa_match else "",
        "emails": emails,
        "phones": phones,
        "socials": socials,
        "ads_pixels": tech["ads_pixels"],
        "has_paid_ads": tech["has_paid_ads"],
        "booking_tools": tech["booking_tools"],
        "chat_widgets": tech["chat_widgets"],
        "subpages_checked": [],
        "gaps_list": gaps,
        "website_status": "WEBSITE EXISTS — TECHNICAL ISSUE OBSERVED",
        "gap_summary": f"{cms} site ({latency_s}s): " + "; ".join(gaps) + ".",
        "error": None,
    }


def _merge_subpage_signals(base_audit: dict[str, Any], sub_url: str, sub_html: str) -> None:
    """Merge contact emails, phones, socials, WhatsApp, and forms from subpages."""
    sub_low = sub_html.lower()
    base_audit["emails"] = sorted(set(base_audit["emails"]) | set(extract_clean_emails(sub_html)))[:8]
    base_audit["phones"] = sorted(set(base_audit["phones"]) | set(extract_phones(sub_html)))[:6]

    for k, v in extract_socials(sub_html).items():
        base_audit["socials"].setdefault(k, v)

    sub_tech = detect_marketing_tech(sub_low)
    merged_pixels = list(dict.fromkeys(base_audit["ads_pixels"] + sub_tech["ads_pixels"]))
    base_audit["ads_pixels"] = merged_pixels
    base_audit["has_paid_ads"] = base_audit["has_paid_ads"] or sub_tech["has_paid_ads"]
    base_audit["booking_tools"] = list(dict.fromkeys(base_audit["booking_tools"] + sub_tech["booking_tools"]))
    base_audit["chat_widgets"] = list(dict.fromkeys(base_audit["chat_widgets"] + sub_tech["chat_widgets"]))

    if not base_audit["has_whatsapp"]:
        wa_match = re.search(r"https?://(?:wa\.me|api\.whatsapp\.com|wa\.link|chat\.whatsapp\.com)/[^\s\"'<>]+", sub_html, re.I)
        if wa_match or re.search(r"(?:wa\.me|api\.whatsapp\.com|whatsapp://|wa\.link)", sub_html, re.I):
            base_audit["has_whatsapp"] = True
            if wa_match and not base_audit["whatsapp_url"]:
                base_audit["whatsapp_url"] = wa_match.group(0)
            base_audit["gaps_list"] = [g for g in base_audit["gaps_list"] if "wa=False" not in g]

    base_audit["subpages_checked"].append(sub_url)
    base_audit["gap_summary"] = (
        f"{base_audit['cms']} site ({base_audit['latency_s']}s): " + "; ".join(base_audit["gaps_list"]) + "."
    )


def audit_url(url: str, timeout: int = 6, deep: bool = True) -> dict[str, Any]:
    """Fetch and audit a URL, optionally crawling up to 2 same-origin contact/about pages."""
    if not url or any(dom in url.lower() for dom in SOCIAL_DOMAINS):
        return audit_html(url, "", None, url, 0.0, "NO_INDEPENDENT_SITE")

    res = fetch_page(url, timeout=timeout)
    report = audit_html(
        url,
        res["html"],
        res["status"],
        res["final_url"],
        res["latency_s"],
        res["error"],
        ssl_valid=res.get("ssl_valid"),
        ssl_error=res.get("ssl_error"),
    )

    if deep and res["html"] and (not report["emails"] or not report["phones"] or not report["socials"]):
        subpages = _find_contact_subpages(res["final_url"] or url, res["html"], limit=2)
        for sub_url in subpages:
            sub_res = fetch_page(sub_url, timeout=timeout)
            if sub_res["html"]:
                _merge_subpage_signals(report, sub_url, sub_res["html"])

    return report


def audit_candidate(record: dict[str, Any], timeout: int = 6, deep: bool = True) -> dict[str, Any]:
    """Attach live audit telemetry to a candidate dictionary."""
    out = dict(record)
    out["audit"] = audit_url(str(record.get("website") or ""), timeout=timeout, deep=deep)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LeadForge live website, contact & ad-tech auditor")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_urls = sub.add_parser("check-url", help="Audit one or more URLs and print JSON results")
    p_urls.add_argument("urls", nargs="+", help="URLs to check")
    p_urls.add_argument("--timeout", type=int, default=6)
    p_urls.add_argument("--no-deep", action="store_true", help="Skip /contact and /about crawl")

    p_batch = sub.add_parser("audit", help="Audit a JSON list of candidate dicts")
    p_batch.add_argument("--input", required=True, help="Path to JSON array of candidate dicts")
    p_batch.add_argument("--out", required=True, help="Path to write audited JSON")
    p_batch.add_argument("--workers", type=int, default=10)
    p_batch.add_argument("--timeout", type=int, default=6)
    p_batch.add_argument("--no-deep", action="store_true", help="Skip /contact and /about crawl")

    args = parser.parse_args(argv)
    deep = not getattr(args, "no_deep", False)
    if args.cmd == "check-url":
        results = [{"url": u, "audit": audit_url(u, timeout=args.timeout, deep=deep)} for u in args.urls]
        print(json.dumps(results, indent=2))
        return 0

    with open(args.input, "r", encoding="utf-8") as fh:
        candidates = json.load(fh)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        audited = list(pool.map(lambda c: audit_candidate(c, timeout=args.timeout, deep=deep), candidates))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(audited, fh, indent=2)
    wa_true = sum(1 for c in audited if c.get("audit", {}).get("has_whatsapp"))
    ads_true = sum(1 for c in audited if c.get("audit", {}).get("has_paid_ads"))
    print(f"Audited {len(audited)} candidates -> {args.out} (wa=True: {wa_true}, paid_ads=True: {ads_true})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
