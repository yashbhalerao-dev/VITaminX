"""Extension E6: Recurring hotspots and possible root-cause analysis.

Distinguishes:
  * Multiple reports of ONE incident (same incident/group or tight burst within a few days)
    -> counts as 1 incident, NOT a recurring hotspot.
  * Separate incidents in the same locality/asset separated by time (default >= 30 days)
    with an intervening repair -> evidence of a possible recurring root cause.

Every finding cites case IDs, dates, and locations, explicitly states uncertainty and
alternative causes, and proposes a preventive inspection for officer review.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime

from django.utils import timezone

from core.models import Category, HistoricalCase
from grievances.models import Grievance, InspectionProposal

from . import actions

MIN_RECURRENCE_GAP_DAYS = 30


def _parse_date(val) -> date:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val or "").strip()
    if "T" in s:
        s = s.split("T", 1)[0]
    return date.fromisoformat(s)


def _norm_loc(val: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (val or "").lower())).strip()


def _extract_asset(text: str) -> str:
    m = re.search(r"\b(valve|pipe|pipeline|transformer|pole|drain|culvert|tank|borewell|pump|meter)\b", (text or "").lower())
    return m.group(1) if m else ""


def _collapse_incidents(records: list[dict]) -> list[dict]:
    """Group multiple reports of ONE incident before counting recurrence."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        inc = (r.get("incident_id") or "").strip()
        if inc:
            key = f"inc:{inc}"
        else:
            key = f"single:{r['case_id']}"
        grouped[key].append(r)

    incidents: list[dict] = []
    for key, items in grouped.items():
        items_sorted = sorted(items, key=lambda x: _parse_date(x["filed_on"]))
        first = items_sorted[0]
        # Earliest repair date recorded among members of this incident
        repairs = [_parse_date(x["repaired_on"]) for x in items_sorted if x.get("repaired_on")]
        incidents.append({
            "incident_key": key,
            "category_id": first.get("category_id") or "",
            "taluka": first.get("taluka") or "",
            "locality": first.get("locality") or "",
            "asset": first.get("asset") or _extract_asset(first.get("text", "")),
            "filed_on": _parse_date(first["filed_on"]),
            "repaired_on": min(repairs) if repairs else None,
            "reports": items_sorted,
            "report_ids": [x["case_id"] for x in items_sorted],
            "report_count": len(items_sorted),
        })
    return incidents


def analyze_records(records: list[dict], *, min_gap_days: int = MIN_RECURRENCE_GAP_DAYS) -> list[dict]:
    """Analyze a list of report dicts and return hotspot assessments (pure, DB-free).

    Each input record supports:
      case_id, category_id, taluka, locality, filed_on (date/ISO),
      repaired_on (optional date/ISO), incident_id (optional), asset (optional), text (optional).
    """
    incidents = _collapse_incidents(records)
    buckets: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for inc in incidents:
        loc_norm = _norm_loc(inc["locality"])
        buckets[(inc["category_id"], inc["taluka"], loc_norm)].append(inc)

    findings: list[dict] = []
    for (cat_id, taluka, loc_norm), incs in buckets.items():
        incs_sorted = sorted(incs, key=lambda x: x["filed_on"])
        all_reports = [r for inc in incs_sorted for r in inc["reports"]]
        # Determine separate incidents at least min_gap_days apart
        distinct_chain = [incs_sorted[0]]
        intervening_repairs: list[dict] = []
        for inc in incs_sorted[1:]:
            prev = distinct_chain[-1]
            gap = (inc["filed_on"] - prev["filed_on"]).days
            if gap >= min_gap_days:
                if prev["repaired_on"] and prev["repaired_on"] <= inc["filed_on"]:
                    intervening_repairs.append({
                        "incident_key": prev["incident_key"],
                        "case_ids": prev["report_ids"],
                        "repaired_on": prev["repaired_on"].isoformat(),
                        "next_incident_on": inc["filed_on"].isoformat(),
                        "days_after_repair": (inc["filed_on"] - prev["repaired_on"]).days,
                    })
                distinct_chain.append(inc)

        is_broad_only = not bool(loc_norm)
        is_recurring = len(distinct_chain) >= 2
        if is_recurring and intervening_repairs and not is_broad_only:
            confidence = "HIGH"
        elif is_recurring and intervening_repairs:
            confidence = "MEDIUM"
        elif is_recurring:
            confidence = "LOW"
        else:
            confidence = "NONE"

        citations = [
            {
                "case_id": r["case_id"],
                "filed_on": _parse_date(r["filed_on"]).isoformat(),
                "repaired_on": _parse_date(r["repaired_on"]).isoformat() if r.get("repaired_on") else None,
                "taluka": r.get("taluka") or "",
                "locality": r.get("locality") or "",
                "incident_id": r.get("incident_id") or "",
            }
            for r in sorted(all_reports, key=lambda x: _parse_date(x["filed_on"]))
        ]
        asset = next((inc["asset"] for inc in incs_sorted if inc["asset"]), "")
        loc_display = incs_sorted[0]["locality"] or f"{taluka} (broad taluka match)"

        if not is_recurring:
            hypothesis = (
                f"{len(all_reports)} report(s) map to 1 single incident ({distinct_chain[0]['incident_key']}) — "
                "not a recurring hotspot."
            )
            uncertainty = (
                "Multiple reports filed close together indicate one active event reported by several people, "
                "not repeated failures over time."
            )
            alternatives = ["Single ongoing incident generating duplicate citizen reports"]
            action = "Handle as one coordinated incident; no recurrence inspection required yet."
        else:
            rep_note = (
                f"{len(intervening_repairs)} intervening repair(s) documented before the failure returned"
                if intervening_repairs
                else "no verified intervening repair found — confidence reduced"
            )
            asset_phrase = f"damaged or aging {asset}" if asset else "underlying local infrastructure fault"
            hypothesis = (
                f"Estimate only: {len(distinct_chain)} separate incidents over time in {loc_display} ({taluka}) "
                f"with {rep_note}. Possible root cause: {asset_phrase}."
            )
            uncertainty_parts = ["Recurrence correlation is an estimate for officer review, not a confirmed engineering diagnosis."]
            if not intervening_repairs:
                uncertainty_parts.append("Without a corroborated repair record between incidents, this could be an unresolved prior issue.")
            if is_broad_only:
                uncertainty_parts.append("Matched on broad taluka only without exact locality/asset.")
            uncertainty = " ".join(uncertainty_parts)
            alternatives = [
                f"Adjacent {asset or 'infrastructure'} segment failure rather than the exact same component",
                "Temporary patch / incomplete previous repair",
                "Seasonal pressure, heavy rainfall, or increased demand spike",
            ]
            action = (
                f"Preventive inspection proposed for {loc_display} ({taluka})"
                + (f": inspect {asset}, joints, and pressure/load conditions." if asset else ": inspect site history and root asset condition.")
            )

        findings.append({
            "cluster_key": f"{cat_id}:{taluka}:{loc_norm or 'broad'}",
            "category_id": cat_id,
            "taluka": taluka,
            "locality": incs_sorted[0]["locality"],
            "asset_hint": asset,
            "report_count": len(all_reports),
            "distinct_incidents": len(distinct_chain),
            "is_recurring": is_recurring,
            "has_intervening_repair": bool(intervening_repairs),
            "intervening_repairs": intervening_repairs,
            "confidence": confidence,
            "case_ids": citations,
            "hypothesis": hypothesis,
            "uncertainty_note": uncertainty,
            "alternative_causes": alternatives,
            "recommended_action": action,
            "broad_only": is_broad_only,
        })
    findings.sort(key=lambda f: (not f["is_recurring"], f["confidence"] != "HIGH", -f["distinct_incidents"]))
    return findings


def demo_fixture_records() -> list[dict]:
    """Exact E6 demo fixture from PROJECT_MASTER_CONTEXT.md (separate from H)."""
    return [
        {
            "case_id": "L101", "category_id": "C003", "taluka": "Nanded", "locality": "Market Road",
            "filed_on": "2026-12-29", "incident_id": "INC-DEMO-BURST", "asset": "valve",
            "text": "Market Road water valve leaking heavily since morning.",
        },
        {
            "case_id": "L102", "category_id": "C003", "taluka": "Nanded", "locality": "Market Road",
            "filed_on": "2026-12-29", "incident_id": "INC-DEMO-BURST", "asset": "valve",
            "text": "Pipe valve near Market Road still spraying water.",
        },
        {
            "case_id": "L103", "category_id": "C003", "taluka": "Nanded", "locality": "Market Road",
            "filed_on": "2026-12-29", "incident_id": "INC-DEMO-BURST", "asset": "valve",
            "text": "Water leak at Market Road main valve wasting water.",
        },
        {
            "case_id": "L041", "category_id": "C003", "taluka": "Nanded", "locality": "Market Road",
            "filed_on": "2026-09-07", "repaired_on": "2026-09-09", "incident_id": "INC-DEMO-SEPT", "asset": "valve",
            "text": "Market Road valve leak repaired by replacing seal.",
        },
    ]


def demo_compare() -> dict:
    """Compare single-incident burst (L101-L103) vs recurring incident with prior repair (L041 + burst)."""
    burst_only = analyze_records(demo_fixture_records()[:3])
    with_prior_repair = analyze_records(demo_fixture_records())
    without_repair_record = [dict(r) for r in demo_fixture_records()]
    without_repair_record[3].pop("repaired_on", None)
    without_repair = analyze_records(without_repair_record)
    return {
        "burst_only": burst_only[0],
        "with_prior_repair": with_prior_repair[0],
        "without_repair_record": without_repair[0],
        "explanation": (
            "L101-L103 all refer to the same Market Road valve incident on 2026-12-29 -> 1 incident, NOT recurring. "
            "Adding L041 (filed 2026-09-07, repaired 2026-09-09) yields 2 separate incidents >30 days apart with an "
            "intervening repair -> HIGH confidence recurring hotspot. Removing the repair date lowers confidence to LOW."
        ),
    }


def detect_live_hotspots(*, persist: bool = True, min_gap_days: int = MIN_RECURRENCE_GAP_DAYS) -> list[dict]:
    """Scan live grievances and non-sensitive historical records for recurring hotspots."""
    records: list[dict] = []
    for g in Grievance.objects.filter(identity_hiding=False).select_related("category", "group"):
        if not g.category_id or not g.taluka:
            continue
        records.append({
            "case_id": g.reference_no,
            "category_id": g.category_id,
            "taluka": g.taluka,
            "locality": g.locality,
            "filed_on": g.created_at,
            "repaired_on": g.resolved_at if g.status in {"CLOSED", "RESOLVED_PENDING"} else None,
            "incident_id": g.group.code if g.group_id else "",
            "text": g.description[:200],
        })
    for h in HistoricalCase.objects.filter(identity_hiding=False):
        if not h.category_id or not h.taluka:
            continue
        records.append({
            "case_id": h.grievance_id,
            "category_id": h.category_id,
            "taluka": h.taluka,
            "locality": h.locality,
            "filed_on": h.submission_date,
            "repaired_on": h.resolution_date,
            "incident_id": "",
            "text": h.complaint_text[:200],
        })

    recurring = [f for f in analyze_records(records, min_gap_days=min_gap_days) if f["is_recurring"]]
    if persist:
        for f in recurring[:30]:
            cat = Category.objects.filter(category_id=f["category_id"]).first()
            prop, _ = InspectionProposal.objects.update_or_create(
                cluster_key=f["cluster_key"],
                defaults={
                    "category": cat,
                    "taluka": f["taluka"],
                    "locality": f["locality"][:80],
                    "asset_hint": f["asset_hint"][:120],
                    "incident_count": f["distinct_incidents"],
                    "case_ids": f["case_ids"][:20],
                    "intervening_repairs": f["intervening_repairs"][:10],
                    "confidence": f["confidence"],
                    "hypothesis": f["hypothesis"],
                    "alternative_causes": f["alternative_causes"],
                    "uncertainty_note": f["uncertainty_note"],
                    "recommended_action": f["recommended_action"],
                },
            )
            f["proposal_id"] = prop.pk
            f["proposal_status"] = prop.status
            f["review_reason"] = prop.review_reason
    return recurring


def review_proposal(proposal: InspectionProposal, *, decision: str, reason: str, actor_user=None, actor_name: str = "") -> InspectionProposal:
    dec = (decision or "").strip().upper()
    if dec not in {"ACCEPTED", "DISMISSED"}:
        raise ValueError("Decision must be ACCEPTED or DISMISSED.")
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise ValueError("Provide a reason (at least 5 characters) for this decision.")
    proposal.status = dec
    proposal.review_reason = reason[:500]
    proposal.reviewed_by = actor_user if getattr(actor_user, "is_authenticated", False) else None
    proposal.reviewed_at = timezone.now()
    proposal.save(update_fields=["status", "review_reason", "reviewed_by", "reviewed_at", "updated_at"])
    actions.audit(
        action=f"hotspot_proposal_{dec.lower()}",
        target=proposal.cluster_key,
        actor="HUMAN_OFFICER",
        actor_name=actor_name,
        agent="HotspotAgent",
        reasoning=reason[:300],
        payload={"proposal_id": proposal.pk, "decision": dec, "confidence": proposal.confidence},
    )
    return proposal
