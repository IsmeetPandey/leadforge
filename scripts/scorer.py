#!/usr/bin/env python3
"""Deterministic Q-Score engine, profile filter & tailored outreach generator."""

import re
from typing import Any

PROFILES = ("all", "no-website", "tech-gaps", "no-whatsapp", "ad-bleed")
FREE_EMAIL_DOMAINS = ("@gmail.com", "@yahoo.com", "@hotmail.com", "@outlook.com", "@icloud.com")


def _extract_review_num(review_count: Any) -> int:
    m = re.search(r"(\d[\d,]*)", str(review_count or ""))
    if not m:
        return 0
    return int(m.group(1).replace(",", ""))


def passes_profile(candidate: dict[str, Any], profile: str = "all") -> tuple[bool, str]:
    """Check whether an audited candidate matches the requested prospecting profile."""
    prof = (profile or "all").strip().lower()
    if prof not in PROFILES:
        raise ValueError(f"Unsupported profile {profile!r}; choose from {PROFILES}")

    audit = candidate.get("audit") or {}
    wst = candidate.get("website_status") or audit.get("website_status") or ""
    has_wa = bool(audit.get("has_whatsapp") if "has_whatsapp" in audit else candidate.get("has_whatsapp"))
    status = audit.get("status")
    latency = audit.get("latency_s")
    has_vp = audit.get("has_viewport")
    has_form = audit.get("has_form")
    ssl_valid = audit.get("ssl_valid")
    has_paid_ads = bool(audit.get("has_paid_ads"))

    if prof == "all":
        return True, "Matched profile: all"
    if prof == "no-website":
        if wst == "NO INDEPENDENT WEBSITE FOUND" or status is None or (isinstance(status, int) and status >= 500):
            return True, "Matched profile: no-website"
        return False, "Rejected: active independent website already exists (--profile no-website)"
    if prof == "no-whatsapp":
        if not has_wa:
            return True, "Matched profile: no-whatsapp"
        return False, "Rejected: WhatsApp instant capture already active (wa=True)"
    if prof == "ad-bleed":
        has_leak = (not has_form) or (not has_wa) or (isinstance(latency, (int, float)) and latency >= 2.2) or (has_vp is False) or (ssl_valid is False)
        if has_paid_ads and has_leak:
            return True, "Matched profile: ad-bleed (paying for ads with website conversion gaps)"
        return False, "Rejected: requires active paid ad pixels + capture/speed gap (--profile ad-bleed)"

    # tech-gaps
    has_gap = (
        wst == "NO INDEPENDENT WEBSITE FOUND"
        or status is None
        or (isinstance(status, int) and status >= 400)
        or ssl_valid is False
        or has_vp is False
        or has_form is False
        or not has_wa
        or (isinstance(latency, (int, float)) and latency >= 2.2)
    )
    if has_gap:
        return True, "Matched profile: tech-gaps"
    return False, "Rejected: no measurable website gaps observed"


def score_lead(candidate: dict[str, Any], audit: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute a deterministic 0-100 Q-Score and breakdown from live audit signals."""
    aud = audit or candidate.get("audit") or {}
    wst = candidate.get("website_status") or aud.get("website_status") or ""
    status = aud.get("status")
    latency = aud.get("latency_s")
    has_vp = aud.get("has_viewport")
    has_form = aud.get("has_form")
    has_wa = bool(aud.get("has_whatsapp") if "has_whatsapp" in aud else candidate.get("has_whatsapp"))
    ssl_valid = aud.get("ssl_valid")
    has_paid_ads = bool(aud.get("has_paid_ads"))
    rating = float(candidate.get("rating") or 0)
    rev_num = _extract_review_num(candidate.get("review_count"))
    email = str(candidate.get("email") or "").lower()

    url_low = str(candidate.get("website") or aud.get("final_url") or "").lower()
    non_https = url_low.startswith("http://")

    pts_site = 0
    if wst == "NO INDEPENDENT WEBSITE FOUND" or status is None or (isinstance(status, int) and status >= 500):
        pts_site = 30
    elif ssl_valid is False or has_vp is False or (isinstance(status, int) and status >= 400):
        pts_site = 26
    elif non_https or (has_paid_ads and (has_form is False and not has_wa)):
        pts_site = 22
    elif isinstance(latency, (int, float)) and latency >= 2.2:
        pts_site = 18
    else:
        pts_site = 12

    pts_leak = 0
    if has_form is False:
        pts_leak += 10
    if not has_wa:
        pts_leak += 10
    if isinstance(latency, (int, float)) and latency >= 2.2:
        pts_leak += 5
    if has_paid_ads and (has_form is False or not has_wa):
        pts_leak = max(pts_leak, 25)
    pts_leak = min(25, pts_leak)

    pts_reviews = 0
    if rating >= 4.7 and rev_num >= 50:
        pts_reviews = 20
    elif rating >= 4.4 and rev_num >= 20:
        pts_reviews = 16
    elif rating >= 4.1:
        pts_reviews = 12

    pts_brand = 15 if any(dom in email for dom in FREE_EMAIL_DOMAINS) else (10 if has_paid_ads else 6)
    pts_dm = 10 if (str(candidate.get("owner") or "").strip() and str(candidate.get("address") or "").strip()) else 5

    total = max(0, min(100, pts_site + pts_leak + pts_reviews + pts_brand + pts_dm))
    tier = (
        "Priority 1 — High-value"
        if total >= 85
        else "Priority 2 — Strong"
        if total >= 70
        else "Priority 3 — Research further"
        if total >= 55
        else "Low priority / reject"
    )
    return {
        "score": total,
        "priority_tier": tier,
        "breakdown": {
            "site_or_presence": pts_site,
            "lead_leakage": pts_leak,
            "review_velocity": pts_reviews,
            "brand_credibility": pts_brand,
            "decision_maker": pts_dm,
        },
    }


def build_recommendations(candidate: dict[str, Any], aud: dict[str, Any], score_info: dict[str, Any]) -> tuple[str, str, str]:
    """Generate data-grounded Recommended Service, Commercial Opportunity, and Outreach Hook."""
    company = str(candidate.get("company") or "this business")
    city = str(candidate.get("city") or "your area")
    reviews = str(candidate.get("review_count") or "strong reviews")
    rating = candidate.get("rating", 4.5)
    cms = aud.get("cms") or "Custom"
    latency = aud.get("latency_s")
    pixels = aud.get("ads_pixels") or []
    gaps = aud.get("gaps_list") or []
    wst = candidate.get("website_status") or aud.get("website_status") or ""

    if wst == "NO INDEPENDENT WEBSITE FOUND":
        service = "High-Converting Mobile Website + Instant WhatsApp Quote & Booking Flow"
        opportunity = f"{company} holds {rating} stars ({reviews}) with directory-only presence — high offline demand leaking to web-enabled competitors."
        hook = f"Saw {company}'s {rating}-star reputation ({reviews}) in {city}, but searches still land only on directory pages. Built a fast mobile quote prototype with instant WhatsApp routing—worth a 30-sec look?"
        return service, opportunity, hook

    parts = []
    if aud.get("has_paid_ads"):
        parts.append("Ad-Landing CRO")
    if isinstance(latency, (int, float)) and latency >= 2.2:
        parts.append(f"{cms} Speed Rescue")
    if aud.get("ssl_valid") is False:
        parts.append("SSL Repair")
    if not aud.get("has_form") or not aud.get("has_whatsapp"):
        parts.append("Instant Quote Form & WhatsApp Triage")
    service = " + ".join(parts) if parts else f"{cms} Conversion & AI Lead Capture Upgrade"

    ad_note = f" while actively running {' & '.join(pixels)}" if pixels else ""
    gap_note = ", ".join(gaps[:2]) if gaps else "conversion friction"
    opportunity = f"{company} ({rating} stars, {reviews}) exhibits {gap_note}{ad_note}."
    hook = (
        f"Noticed {company}'s {rating}-star track record in {city}"
        + (f" and active {'/'.join(pixels)} campaigns" if pixels else "")
        + f", yet the site shows {gap_note}. Fixing that capture gap can turn existing traffic into immediate booked calls."
    )
    return service, opportunity, hook


def enrich_candidate(candidate: dict[str, Any], audit_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Merge live audit results and deterministic scoring/outreach fields into a candidate dict."""
    out = dict(candidate)
    aud = audit_data or out.get("audit") or {}
    if aud:
        out["audit"] = aud

    if not out.get("email") and aud.get("emails"):
        out["email"] = aud["emails"][0]
    if not out.get("phone") and aud.get("phones"):
        out["phone"] = aud["phones"][0]

    socials = aud.get("socials") or {}
    if not out.get("profile_url"):
        out["profile_url"] = (
            socials.get("linkedin")
            or socials.get("instagram")
            or socials.get("facebook")
            or str(out.get("website") or "")
        )

    if not out.get("website_status") and aud.get("website_status"):
        out["website_status"] = aud["website_status"]
    if not out.get("observed_issues") and aud.get("gap_summary"):
        out["observed_issues"] = aud["gap_summary"]

    has_wa = aud.get("has_whatsapp")
    if has_wa is True:
        out["whatsapp_status"] = "WHATSAPP WIDGET / LINK DETECTED ON SITE"
        out["whatsapp_link"] = aud.get("whatsapp_url") or "Detected on website"
    elif has_wa is False:
        out["whatsapp_status"] = "NO WHATSAPP WIDGET DETECTED ON WEBSITE"
        out["whatsapp_link"] = "None"

    score_info = score_lead(out, aud)
    if not out.get("score"):
        out["score"] = score_info["score"]

    service, opportunity, hook = build_recommendations(out, aud, score_info)
    if not out.get("recommended_service"):
        out["recommended_service"] = service
    if not out.get("commercial_opportunity"):
        out["commercial_opportunity"] = opportunity
    if not out.get("outreach_hook"):
        out["outreach_hook"] = hook

    if not out.get("technical_notes") and aud:
        pixels_str = ",".join(aud.get("ads_pixels") or []) or "none"
        out["technical_notes"] = (
            f"Live audit: HTTP {aud.get('status')} ({aud.get('latency_s')}s) {aud.get('cms')}; "
            f"ssl={aud.get('ssl_valid')}, vp={aud.get('has_viewport')}, form={aud.get('has_form')}, "
            f"wa={aud.get('has_whatsapp')}, ads={pixels_str}, subpages={len(aud.get('subpages_checked') or [])}."
        )

    return out
