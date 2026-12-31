"""Duplicate grouping and recurrence detection.

Two reports are treated as the same incident when ALL of these hold (so every grouping decision can be explained):
  1. same category,  2. same taluka,  3. same locality unless one of them is missing,
  4. reported within WINDOW_DAYS of each other and the earlier one is still open,
  5. the complaint texts are semantically close (embedding cosine above a threshold that depends on the embedder).

Each report keeps its own reference number, status, policy decision and audit trail. The group only shares evidence:
the number of *distinct* reporters feeds the priority score (capped, so volume alone cannot dominate), and officers see
one incident instead of ten tickets. Recurrence (the same problem keeps coming back after earlier ones were fixed)
is counted separately and can trigger an escalation to the District Grievance Coordination Cell.
"""
from __future__ import annotations

import hashlib
import re
import zlib
from datetime import timedelta

import numpy as np
from django.db import connection, transaction
from django.utils import timezone

from core import geo as geo_core
from grievances.models import OPEN_STATUSES, Grievance, IncidentGroup, PolicyViolation, Status

from . import actions, priority

WINDOW_DAYS = 14
RECURRENCE_DAYS = 90
MAX_GPS_DISTANCE_KM = 5.0  # distinct GPS sites farther than this are not auto-grouped even in the same taluka
CHRONIC_AT = 3  # earlier fixed-then-returned reports needed to call a problem chronic
THRESHOLD = {"local": 0.42, "remote": 0.72}

_LANDMARK_GROUPS = (
    ("bus_stand", ("bus stand", "bus stop", "depot", "बस स्थानक", "बस स्टॉप", "बस अड्डा")),
    ("railway_station", ("railway station", "train station", "रेल्वे स्टेशन", "रेलवे स्टेशन")),
    ("school", ("school", "college", "शाळा", "स्कूल", "महाविद्यालय")),
    ("hospital", ("hospital", "clinic", "phc", "रुग्णालय", "अस्पताल", "दवाखाना")),
    ("market", ("market", "bazaar", "बाजार", "मार्केट")),
    ("valve_pipe", ("valve", "pipe", "pipeline", "पाईप", "पाइप", "नल")),
    ("transformer_pole", ("transformer", "pole", "substation", "ट्रान्सफॉर्मर", "खांब", "खंभा")),
)


def _norm_place(value: str) -> str:
    return re.sub(r"\b(town|nagar|gaon|wadi|camp)\b", "", (value or "").lower()).strip()


def _detect_landmark_tags(text: str) -> set[str]:
    low = (text or "").lower()
    tags: set[str] = set()
    for name, kws in _LANDMARK_GROUPS:
        if any(kw in low for kw in kws):
            tags.add(name)
    return tags


def has_context_conflict(a: Grievance, b: Grievance) -> tuple[bool, str]:
    """Prevent false-positive grouping when two complaints name clearly distinct specific landmarks/assets."""
    ta = _detect_landmark_tags(f"{a.locality} {a.description}")
    tb = _detect_landmark_tags(f"{b.locality} {b.description}")
    # Only flag conflict when each mentions a single distinct major facility/landmark category and they don't overlap
    if len(ta) == 1 and len(tb) == 1 and ta.isdisjoint(tb):
        return True, f"Conflicting landmark/asset context ({next(iter(ta))} vs {next(iter(tb))})"
    return False, ""


def same_place(a: Grievance, b: Grievance) -> bool:
    if (a.taluka or "") != (b.taluka or ""):
        return False
    la, lb = _norm_place(a.locality), _norm_place(b.locality)
    if la and lb and not (la == lb or la in lb or lb in la):
        return False
    # If both reports include consented GPS coordinates, block false positives far apart
    if a.geo_lat is not None and a.geo_lng is not None and b.geo_lat is not None and b.geo_lng is not None:
        if geo_core.distance_km((a.geo_lat, a.geo_lng), (b.geo_lat, b.geo_lng)) > MAX_GPS_DISTANCE_KM:
            return False
    return True


def evaluate_pair(g: Grievance, anchor: Grievance) -> dict:
    """Multi-factor explainable match evaluation between two grievances (semantic + geo + temporal + category/context)."""
    model_name = g.embedding_model or anchor.embedding_model or "local-hash-1024"
    thr = _threshold(model_name)
    reasons: list[str] = []
    blockers: list[str] = []

    category_match = bool(g.category_id and g.category_id == anchor.category_id)
    if category_match:
        reasons.append(f"same category ({g.category_id})")
    else:
        blockers.append("different category")

    # Embedding similarity
    models_compatible = bool(g.embedding and anchor.embedding and g.embedding_model == anchor.embedding_model)
    sim = float(np.dot(np.asarray(g.embedding, dtype=np.float32), np.asarray(anchor.embedding, dtype=np.float32))) if models_compatible else 0.0
    semantic_ok = models_compatible and sim >= thr
    if not models_compatible:
        blockers.append("embedding missing or produced by a different model")
    elif semantic_ok:
        reasons.append(f"semantic similarity {sim:.2f} >= {thr:.2f}")
    else:
        blockers.append(f"semantic similarity {sim:.2f} < {thr:.2f}")

    # Geographic match
    taluka_match = (g.taluka or "") == (anchor.taluka or "")
    la, lb = _norm_place(g.locality), _norm_place(anchor.locality)
    if not taluka_match:
        loc_status = "taluka_mismatch"
        blockers.append(f"different taluka ({g.taluka or '-'} vs {anchor.taluka or '-'})")
    elif not la or not lb:
        loc_status = "missing_locality"
        reasons.append(f"same taluka ({g.taluka}); locality missing on at least one report (flagged for review)")
    elif la == lb:
        loc_status = "exact"
        reasons.append(f"exact locality match ({g.locality})")
    elif la in lb or lb in la:
        loc_status = "partial"
        reasons.append(f"compatible locality ({g.locality} ~ {anchor.locality})")
    else:
        loc_status = "mismatch"
        blockers.append(f"different locality ({g.locality} vs {anchor.locality})")

    distance_km = None
    if g.geo_lat is not None and g.geo_lng is not None and anchor.geo_lat is not None and anchor.geo_lng is not None:
        distance_km = round(geo_core.distance_km((g.geo_lat, g.geo_lng), (anchor.geo_lat, anchor.geo_lng)), 2)
        if distance_km > MAX_GPS_DISTANCE_KM:
            blockers.append(f"GPS coordinates {distance_km:.2f} km apart (> {MAX_GPS_DISTANCE_KM} km limit)")
        else:
            reasons.append(f"GPS proximity {distance_km:.2f} km")

    # Temporal match
    delta_h = abs((g.created_at - anchor.created_at).total_seconds()) / 3600.0
    delta_d = delta_h / 24.0
    within_window = delta_d <= WINDOW_DAYS and anchor.status in OPEN_STATUSES
    if anchor.status not in OPEN_STATUSES:
        blockers.append(f"earlier report is {anchor.status} (closed/intervening repair)")
    elif delta_d > WINDOW_DAYS:
        blockers.append(f"reported {delta_d:.1f} days apart (> {WINDOW_DAYS} day window)")
    else:
        reasons.append(f"reported within {delta_d:.1f} day(s) ({delta_h:.1f} h)")

    # Asset / landmark context conflict check
    conflict, conflict_reason = has_context_conflict(g, anchor)
    if conflict:
        blockers.append(conflict_reason)

    geo_score = 1.0 if loc_status == "exact" else (0.8 if loc_status == "partial" else (0.5 if loc_status == "missing_locality" else 0.0))
    if distance_km is not None:
        geo_score = max(0.0, 1.0 - distance_km / (MAX_GPS_DISTANCE_KM * 2)) if distance_km <= MAX_GPS_DISTANCE_KM else 0.0
    temp_score = max(0.0, 1.0 - delta_d / WINDOW_DAYS) if within_window else 0.0
    combined = round(0.50 * max(0.0, sim) + 0.25 * geo_score + 0.15 * temp_score + 0.10 * (1.0 if category_match else 0.0), 4)

    return {
        "anchor_ref": anchor.reference_no,
        "matched": len(blockers) == 0,
        "combined_score": combined,
        "semantic_similarity": round(sim, 4),
        "threshold": thr,
        "semantic_ok": semantic_ok,
        "category_match": category_match,
        "taluka_match": taluka_match,
        "locality_match": loc_status,
        "distance_km": distance_km,
        "hours_apart": round(delta_h, 1),
        "days_apart": round(delta_d, 2),
        "window_days": WINDOW_DAYS,
        "within_window": within_window,
        "context_conflict": conflict,
        "reasons": reasons,
        "blockers": blockers,
    }


def reporter_key(contact: dict | None, session_id: str = "", user=None) -> str:
    """A stable pseudonym for 'who reported', used only to count distinct reporters (never shown)."""
    contact = contact or {}
    if user is not None and getattr(user, "is_authenticated", False):
        raw = f"user:{user.pk}"
    elif contact.get("consent") and (contact.get("phone") or contact.get("email")):
        raw = "contact:" + re.sub(r"\D", "", contact.get("phone", "")) + (contact.get("email", "") or "").lower()
    else:
        raw = f"session:{session_id}"
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def _threshold(model_name: str) -> float:
    return THRESHOLD["local"] if model_name.startswith("local-hash") else THRESHOLD["remote"]


def find_match_with_evidence(g: Grievance):
    if g.sensitive or g.identity_hiding:
        return None, 0.0, None
    """Return (best_existing_grievance, similarity, evidence_dict) or (None, 0.0, None). Does not write anything."""
    if not g.category_id or not g.embedding:
        return None, 0.0, None
    since = timezone.now() - timedelta(days=WINDOW_DAYS)
    candidates = (
    Grievance.objects.filter(
        taluka=g.taluka,
        created_at__gte=since,
        status__in=OPEN_STATUSES,
        embedding_model=g.embedding_model,
        sensitive=False,
        identity_hiding=False,
    )
    .exclude(pk=g.pk)
    .select_related("group")
)
    best, best_sim, best_ev = None, 0.0, None
    for c in candidates:
        # inside an incident, compare with its first report, so that a chain of near matches cannot drift away from it
        anchor = (c.group.members.order_by("created_at", "pk").first() if c.group_id else c) or c
        ev = evaluate_pair(g, anchor)
        if not ev["matched"]:
            continue
        sim = ev["semantic_similarity"]
        if sim > best_sim:
            best, best_sim, best_ev = c, sim, ev
    return best, best_sim, best_ev


def find_match(g: Grievance):
    """Return (best_existing_grievance, similarity) or (None, 0.0). Does not write anything."""
    best, best_sim, _ = find_match_with_evidence(g)
    return best, best_sim


def _key(g: Grievance) -> str:
    return g.reporter_key or f"g{g.pk}"  # a report without a pseudonym counts as its own reporter


def distinct_reporters(group: IncidentGroup) -> int:
    return len({_key(m) for m in group.members.all()}) or 1

def recompute_lead(group: IncidentGroup) -> Grievance | None:
    """Oldest open report is always the lead; auto-promote the next oldest when closed or unlinked."""
    lead = (
        group.members.filter(status__in=OPEN_STATUSES)
        .order_by("created_at", "pk")
        .first()
    )
    if group.lead_report_id != (lead.pk if lead else None):
        group.lead_report = lead
        group.save(update_fields=["lead_report"])
    return lead

def reporters_if_joined(g: Grievance, match: Grievance) -> int:
    """How many different people would be behind the incident once g joins match's incident."""
    keys = {_key(m) for m in match.group.members.all()} if match.group_id else {_key(match)}
    keys.add(_key(g))
    return len(keys)


def recurrence(g: Grievance, match: Grievance | None = None) -> int:
    """Earlier, already-handled reports of the same problem at the same place in the last RECURRENCE_DAYS days.

    Reports that belong to the incident g is joining (the matched report and its group) are the *same* problem, not a
    return of an old one, so they are never counted here.
    """
    if not g.category_id:
        return 0
    since = timezone.now() - timedelta(days=RECURRENCE_DAYS)
    earlier = (Grievance.objects.filter(category_id=g.category_id, taluka=g.taluka, created_at__gte=since,
                                        status__in=[Status.CLOSED, Status.RESOLVED_PENDING]).exclude(pk=g.pk))
    if match is not None:
        earlier = earlier.exclude(pk=match.pk)
        if match.group_id:
            earlier = earlier.exclude(group_id=match.group_id)
    if g.group_id:
        earlier = earlier.exclude(group_id=g.group_id)
    return sum(1 for e in earlier if same_place(g, e))


LOCK_NAMESPACE = 7311  # arbitrary key space for PostgreSQL advisory locks


def _serialize(category_id, taluka) -> None:
    """Make everyone who groups reports for the same category and taluka take turns.

    On PostgreSQL this is a transaction-scoped advisory lock (released at commit, safe behind a connection pooler).
    SQLite already runs write transactions one at a time (BEGIN IMMEDIATE), so nothing more is needed there.
    """
    if connection.vendor != "postgresql":
        return
    key = zlib.crc32(f"{category_id}:{taluka}".encode())
    key = key - 2**32 if key >= 2**31 else key
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_NAMESPACE, key])


def _merge(source: IncidentGroup, target: IncidentGroup) -> None:
    """Two simultaneous reports can each have started a group for the same incident; fold the younger into the older."""
    for m in list(source.members.all()):
        m.group = target
        m.duplicate_note = m.duplicate_note.replace(source.code, target.code)
        m.save(update_fields=["group", "duplicate_note"])
    actions.audit(action="incident_merge", target=target.code, agent="GroupingAgent", tool="grouping.merge", confidence=None,
                  reasoning=f"{source.code} and {target.code} were started by reports filed at the same moment about one incident; merged into {target.code}.")
    source.delete()


def join_incident(g: Grievance, match: Grievance | None, similarity: float = 0.0):
    """Put g into the incident of the report it duplicates. Returns (group, match, similarity), or (None, None, 0.0) if g stands alone.

    Everything happens while holding a lock for this category and taluka, and the search for a duplicate is repeated
    under that lock. So two reports filed at the same moment either find each other or queue up and join one group;
    they never end up in separate groups for one incident.
    """
    if not g.category_id:
        return None, None, 0.0
    with transaction.atomic():
        _serialize(g.category_id, g.taluka)
        g.refresh_from_db(fields=["group"])
        if match is not None:
            match = Grievance.objects.get(pk=match.pk)  # fresh: someone else may have grouped it a moment ago
        else:
            match, similarity = find_match(g)  # a report filed at the same moment becomes visible only now
            if match is None:
                return None, None, 0.0
        mg, gg = match.group, g.group
        if mg and gg and mg.pk != gg.pk:
            keep, drop = sorted((mg, gg), key=lambda x: (x.created_at, x.pk))
            _merge(drop, keep)
            group = keep
        else:
            group = mg or gg or IncidentGroup.create_next(category_id=match.category_id, taluka=match.taluka, locality=match.locality or g.locality)
        for member in (match, g):
            if member.group_id != group.pk:
                member.group = group
                member.save(update_fields=["group"])
        g.duplicate_note = f"Same incident as {group.code}: same category, place and a similar description (similarity {similarity:.2f})."
        g.save(update_fields=["duplicate_note"])
        group.last_report_at = timezone.now()
        group.save(update_fields=["last_report_at"])
        recompute_lead(group)
    return group, match, similarity


def rescore_group(group: IncidentGroup, trace_id: str = "") -> int:
    """After a new independent report joins, recompute the priority of the other open members. Only ever raises it."""
    reporters = distinct_reporters(group)
    raised = 0
    for m in group.members.filter(status__in=OPEN_STATUSES).select_related("category"):
        if not m.category:
            continue
        pr = priority.score(m.category.default_priority, m.urgency, m.people_affected, m.sensitive, distinct_reporters=reporters, recurrence=m.recurrence_count)
        if pr["score"] > m.priority_score + 0.01:
            old = m.priority
            m.priority_score, m.priority_breakdown = pr["score"], pr
            if priority.RANK[pr["label"]] > priority.RANK.get(old, 0):
                m.priority = pr["label"]
            m.save(update_fields=["priority", "priority_score", "priority_breakdown"])
            actions.add_event(m, "AI_SYSTEM", "priority", f"Priority score rose to {pr['score']:.0f} ({m.priority}) because {reporters} different people reported this incident")
            actions.audit(action="priority_rescore", target=m.reference_no, agent="PriorityAgent", tool="priority.score", confidence=None,
                          reasoning=f"{reporters} distinct reporters in {group.code}; priority {old} -> {m.priority} (group effect is capped so volume alone cannot dominate)",
                          trace_id=trace_id, payload={"score": pr["score"], "reporters": reporters})
            raised += 1
    return raised


def escalate_chronic(g: Grievance, coord, trace_id: str = "", model: str = "") -> None:
    """The same problem keeps coming back at the same place: tell the District Grievance Coordination Cell."""
    reason = f"Recurring problem: {g.recurrence_count} earlier reports of the same issue at this place in the last {RECURRENCE_DAYS} days were closed or marked resolved"
    actions.add_event(g, "AI_SYSTEM", "recurrence", reason + f"; flagged to {coord.name}")
    actions.audit(action="recurrence_escalation", target=g.reference_no, agent="GroupingAgent", model=model, tool="escalate", trace_id=trace_id,
                  reasoning=reason + ". The case keeps its normal handler; the coordination cell is informed.", payload={"recurrence": g.recurrence_count})
    actions.create_work_order(g, "ESCALATION", department=coord, trace_id=trace_id, model=model, note="chronic recurring issue")


def manual_link(g: Grievance, target: Grievance, *, actor_name: str, reason: str, trace_id: str = "") -> IncidentGroup:
    """Human reviewer manually links two grievances under one root incident (preserving both references & histories)."""
    reason = (reason or "").strip()[:300]
    if not reason:
        raise ValueError("Give a reason for linking this report.")
    if g.pk == target.pk:
        raise ValueError("Cannot link a complaint to itself.")
    ev = evaluate_pair(g, target)
    with transaction.atomic():
        _serialize(g.category_id or target.category_id, g.taluka or target.taluka)
        g.refresh_from_db(fields=["group"])
        target.refresh_from_db(fields=["group"])
        mg, gg = target.group, g.group
        if mg and gg and mg.pk != gg.pk:
            keep, drop = sorted((mg, gg), key=lambda x: (x.created_at, x.pk))
            _merge(drop, keep)
            group = keep
        else:
            group = mg or gg or IncidentGroup.create_next(
                category_id=target.category_id or g.category_id,
                taluka=target.taluka or g.taluka,
                locality=target.locality or g.locality,
            )
        for member in (target, g):
            if member.group_id != group.pk:
                member.group = group
                member.save(update_fields=["group"])
        g.duplicate_note = f"Linked to {group.code} by officer: {reason}"
        g.save(update_fields=["duplicate_note"])
        group.last_report_at = timezone.now()
        group.save(update_fields=["last_report_at"])
    actions.add_event(g, "HUMAN_OFFICER", "group", f"Linked to root incident {group.code}: {reason}")
    actions.audit(
        action="incident_manual_link", target=g.reference_no, actor="HUMAN_OFFICER", actor_name=actor_name,
        agent="GroupingAgent", tool="grouping.manual_link", reasoning=reason, trace_id=trace_id,
        payload={"incident": group.code, "linked_with": target.reference_no, "match_evidence": ev},
    )
    rescore_group(group, trace_id=trace_id)
    return group


def propagate_incident_update(source_g: Grievance, *, event_type: str, message: str,
                              actor: str = "HUMAN_OFFICER", actor_name: str = "",
                              new_status: str | None = None, new_department=None,
                              trace_id: str = "") -> list[str]:
    """Reflect an officer's update on a root incident across linked OPEN grievances with individual citizen notices.

    Safety guarantees:
      * Never copies another citizen's PII or private text.
      * Never silently closes or auto-resolves linked sensitive grievances.
      * Every linked citizen keeps their own reference number, policy decision, and timeline.
    """
    if not source_g.group_id:
        return []
    group = source_g.group
    updated_refs: list[str] = []
    siblings = (
        group.members.filter(status__in=OPEN_STATUSES)
        .exclude(pk=source_g.pk)
        .select_related("department", "category")
    )
    for sib in siblings:
        try:
            if new_department is not None and sib.department_id != new_department.department_id:
                sib.department = new_department
                sib.assignee = f"{new_department.name} - Duty Officer"
                sib.assigned_to = None
                sib.save(update_fields=["department", "assignee", "assigned_to"])
                actions.add_event(
                    sib, actor, "incident_update",
                    f"Root incident {group.code} update: routed to {new_department.name}",
                )
            if new_status is not None and new_status != sib.status:
                # Never auto-close a sensitive sibling via propagation; keep it under human review
                if new_status == Status.CLOSED and sib.sensitive:
                    actions.add_event(
                        sib, actor, "incident_update",
                        f"Root incident {group.code} was updated to closed; this sensitive report stays open for individual review.",
                    )
                else:
                    actions.set_status(
                        sib, new_status, actor=actor,
                        message=f"Root incident {group.code} update: {message}",
                    )
            elif event_type == "reply":
                dept_label = sib.department.name if sib.department_id else "The department"
                actions.add_event(sib, actor, "officer_reply", f"{dept_label} (incident {group.code}): {message[:400]}")
            elif event_type == "status" and new_status is None:
                actions.add_event(sib, actor, "incident_update", f"Root incident {group.code} update: {message[:400]}")

            notify_key = "replied" if event_type == "reply" else ("closed" if sib.status == Status.CLOSED else "received")
            if notify_key != "received":
                actions.notify(sib, notify_key, trace_id=trace_id)
            else:
                actions.notify(sib, "replied", trace_id=trace_id)

            actions.audit(
                action="incident_update_propagated", target=sib.reference_no, actor=actor, actor_name=actor_name,
                agent="GroupingAgent", tool="grouping.propagate",
                reasoning=f"Propagated {event_type} update from root incident {group.code} ({source_g.reference_no})",
                trace_id=trace_id,
                payload={"incident": group.code, "source_ref": source_g.reference_no, "event_type": event_type, "new_status": new_status},
            )
            updated_refs.append(sib.reference_no)
        except PolicyViolation:
            # Safety gate blocked propagating status to this sibling; record note and preserve sibling safely
            actions.add_event(
                sib, "SYSTEM", "incident_update",
                f"Root incident {group.code} update could not change this complaint's status due to safety rules.",
            )
    return updated_refs


def incident_detail(group: IncidentGroup, lang: str = "en") -> dict:
    """Explainable summary of a root incident and all linked grievances (staff view)."""
    members = list(group.members.select_related("category", "department").order_by("created_at", "pk"))
    anchor = members[0] if members else None
    rows = []
    for m in members:
        ev = evaluate_pair(m, anchor) if (anchor and m.pk != anchor.pk) else None
        rows.append({
            "reference_no": m.reference_no,
            "created_at": m.created_at.isoformat(),
            "status": m.status,
            "priority": m.priority,
            "taluka": m.taluka,
            "locality": "" if m.identity_hiding else m.locality,
            "summary": m.summary,
            "sensitive": m.sensitive,
            "is_anchor": bool(anchor and m.pk == anchor.pk),
            "match_evidence": ev,
        })
    return {
        "code": group.code,
        "category_id": group.category_id,
        "taluka": group.taluka,
        "locality": group.locality,
        "created_at": group.created_at.isoformat(),
        "last_report_at": group.last_report_at.isoformat(),
        "distinct_reporters": distinct_reporters(group),
        "member_count": len(members),
        "place_confirmed": all(bool(_norm_place(m.locality)) for m in members) if members else False,
        "members": rows,
    }
