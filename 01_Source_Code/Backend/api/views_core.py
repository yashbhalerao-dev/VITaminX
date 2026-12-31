"""Officer endpoints for the core capabilities: danger alerts (C1), case signals (C3-C5) and undoing a grouping (C4)."""
from django.db import transaction
from rest_framework.response import Response

from agents import actions, grouping, places, retrieval
from grievances.models import OPEN_STATUSES, AuditLog, ChatSession

from .views import Officer, Supervisor, _visible_or_404

NOTICE, ACK = "danger_notice_shown", "danger_alert_acknowledged"
WEAK_BELOW = {"local": 0.30, "remote": 0.60}  # similarity under which a past case is not a useful precedent


class DangerAlerts(Supervisor):
    """Conversations that mentioned immediate danger and that no person has acknowledged yet, filed or not.

    Read from the append-only audit log. Acknowledging adds a row; a newer danger message opens the alert again."""

    def get(self, request):
        latest = {row.target: row for row in AuditLog.objects.filter(action=NOTICE).order_by("id")}
        acked = dict(AuditLog.objects.filter(action=ACK).order_by("id").values_list("target", "id"))
        rows = sorted((r for t, r in latest.items() if r.id > acked.get(t, 0)), key=lambda r: -r.id)[:50]
        found = ChatSession.objects.filter(session_id__in=[r.target for r in rows]).select_related("grievance")
        sessions = {str(s.session_id): s for s in found}
        alerts = []
        for r in rows:
            s = sessions.get(r.target)
            if not s:
                continue
            said = "\n".join(m["text"] for m in s.messages if m["role"] == "user")[-500:]
            taluka, locality = places.extract_location(said)
            alerts.append({"session_id": r.target, "raised_at": r.timestamp.isoformat(), "indicators": r.payload.get("indicators", []),
                           "language": s.language, "said": said, "taluka": (s.draft or {}).get("taluka") or taluka,
                           "locality": (s.draft or {}).get("locality") or locality,
                           "reference_no": s.grievance.reference_no if s.grievance else None})
        return Response({"alerts": alerts})

    def post(self, request):
        session_id = str(request.data.get("session_id") or "")[:40]
        if not AuditLog.objects.filter(action=NOTICE, target=session_id).exists():
            return Response({"error": "No such alert."}, status=404)
        actions.audit(action=ACK, target=session_id, actor="HUMAN_OFFICER", actor_name=self.request.user.get_username() or "service-key",
                      reasoning=str(request.data.get("note") or "Acknowledged")[:500])
        return Response({"acknowledged": session_id})


class CaseSignals(Officer):
    """What the case page needs beyond the grievance itself: recurrence forecast, weak precedents, unconfirmed place."""

    def get(self, request, ref):
        _, g = _visible_or_404(request, ref)
        embedder = retrieval.active_embedder_and_index()[0].name
        floor = WEAK_BELOW["local" if embedder.startswith("local-hash") else "remote"]
        cases = g.retrieved_cases or []
        weak = [c["case_id"] for c in cases if c.get("similarity", 0) < floor]
        members = list(g.group.members.all()) if g.group_id else []
        return Response({
            "likely_to_recur": g.likely_to_recur, "recurrence_history_months": g.recurrence_history_months,
            "recurrence_count": g.recurrence_count, "weak_cases": weak, "no_strong_precedent": len(weak) == len(cases),
            "incident": g.group.code if g.group_id else None,
            "place_confirmed": all(grouping._norm_place(m.locality) for m in members) if members else None,
        })


def _leave(g, note: str) -> None:
    g.group, g.duplicate_note = None, note
    g.save(update_fields=["group", "duplicate_note"])


class Unlink(Officer):
    """An officer declines a grouping: the report is handled on its own again."""

    def post(self, request, ref):
        access, g = _visible_or_404(request, ref)
        reason = str(request.data.get("reason") or "").strip()[:300]
        if not reason:
            return Response({"error": "Give a reason for separating this report."}, status=400)
        if not g.group_id:
            return Response({"error": "This report is not part of an incident."}, status=400)
        group, code = g.group, g.group.code
        with transaction.atomic():
            _leave(g, f"An officer removed this report from {code}: {reason}")
            rest = list(group.members.all())
            if len(rest) < 2:  # one report is not an incident
                for member in rest:
                    _leave(member, f"{code} was closed: an officer separated its reports")
                group.delete()
        actions.audit(action="incident_unlink", target=g.reference_no, actor="HUMAN_OFFICER", actor_name=access.label, reasoning=reason,
                      payload={"incident": code})
        actions.add_event(g, "HUMAN_OFFICER", "officer_review", f"Removed from incident {code}")
        if g.status in OPEN_STATUSES:
            actions.create_work_order(g, "ROUTING", note=f"separated from {code}: handle on its own")
        return Response({"reference_no": g.reference_no, "incident": None})


class ManualLink(Officer):
    """An officer manually links a complaint to an existing root incident or compatible grievance."""

    def post(self, request, ref):
        from grievances.models import Grievance, IncidentGroup

        access, g = _visible_or_404(request, ref)
        reason = str(request.data.get("reason") or "").strip()[:300]
        target_ref = str(request.data.get("target_reference") or "").strip().upper()
        incident_code = str(request.data.get("incident_code") or "").strip().upper()

        target = None
        if target_ref:
            target = Grievance.objects.filter(reference_no=target_ref).first()
        elif incident_code:
            grp = IncidentGroup.objects.filter(code=incident_code).first()
            target = grp.members.order_by("created_at", "pk").first() if grp else None
        if not target:
            return Response({"error": "Provide a valid target_reference or incident_code."}, status=404)
        if not access.can_see(target):
            return Response({"error": "Target complaint is outside your department."}, status=403)
        try:
            group = grouping.manual_link(g, target, actor_name=access.label, reason=reason)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        return Response({"reference_no": g.reference_no, "incident": group.code, "distinct_reporters": grouping.distinct_reporters(group)})


class IncidentDetail(Officer):
    """Inspect a root incident group with all member grievances and explainable match criteria."""

    def get(self, request, code):
        from django.http import Http404
        from grievances.models import IncidentGroup

        access = self.request and _visible_or_404
        _ = access
        from .permissions import Access

        grp = IncidentGroup.objects.filter(code=code.upper()).first()
        if not grp:
            raise Http404
        if not grp.members.exists():
            raise Http404
        first = grp.members.first()
        if not Access(request).can_see(first):
            raise Http404
        return Response(grouping.incident_detail(grp))
