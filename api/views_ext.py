"""API endpoints for HackFusion 4.0 extensions E1–E7."""
from __future__ import annotations

from datetime import datetime, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.response import Response

from agents import actions, chat, continuity, escalation, hotspots, photos, policy_updates, tasks
from core.models import Department, PolicySnapshot
from grievances.models import Attachment, AuditLog, GrievanceDraft, GrievanceTask, InspectionProposal

from .permissions import Access, filer_error
from .serializers import audit_row
from .views import Officer, Public, Supervisor, _own_or_404, _visible_or_404, lang_of, refuse


def _parse_iso(raw) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    except ValueError:
        return None


def _bundle_from_request(request) -> tuple[str, dict[str, bytes], str]:
    """Extract (version, files_dict, source_label) from either uploaded CSVs or a safe pack folder reference."""
    version = str(request.data.get("version") or "").strip()
    folder_name = str(request.data.get("folder") or "").strip()
    master_override = str(request.data.get("master_override") or "").strip()

    if request.FILES:
        files = {}
        for name in policy_updates.REQUIRED_COLS:
            f = request.FILES.get(name)
            if f:
                files[name] = f.read()
        if not version:
            raise policy_updates.PolicyUpdateError("Provide a policy version (e.g. V2, V3, V4).", status=422)
        return version, files, f"upload {version}"

    if not folder_name:
        raise policy_updates.PolicyUpdateError("Provide 'folder' (e.g. V2, V3, V4) or upload the four CSV files.", status=422)
    folder = policy_updates.safe_pack_folder(folder_name)
    files = policy_updates.load_folder_files(folder)
    label = f"HackFusion_Policy_Updates/{folder_name}"
    if master_override:
        base = policy_updates.POLICY_PACK_DIR.resolve()
        ov = (base / master_override).resolve()
        if base not in ov.parents or not ov.is_file():
            raise policy_updates.PolicyUpdateError(f"Invalid master_override file: {master_override}", status=400)
        files["grievance_category_master.csv"] = ov.read_bytes()
        label += f" (master={master_override})"
    return version or folder_name, files, label


# --- E1: Live policy & schema updates -------------------------------------------------------------
class PolicyList(Officer):
    def get(self, request):
        policy_updates.bootstrap_v1()
        snaps = [
            {
                "version": s.version,
                "seq": s.seq,
                "status": s.status,
                "is_active": s.is_active,
                "digest": s.digest[:16],
                "source_label": s.source_label,
                "summary": s.summary,
                "activated_by": s.activated_by,
                "activated_at": s.activated_at.isoformat() if s.activated_at else None,
            }
            for s in PolicySnapshot.objects.all()
        ]
        active = policy_updates.active_snapshot()
        fields = [
            {"field_id": f.field_id, "prompt": f.prompt, "type": f.field_type, "constraint": f.constraint}
            for f in active.fields.all()
        ]
        packs = []
        if policy_updates.POLICY_PACK_DIR.is_dir():
            for child in sorted(policy_updates.POLICY_PACK_DIR.iterdir()):
                if child.is_dir():
                    packs.append(child.name)
        invalid_files = []
        inv_dir = policy_updates.POLICY_PACK_DIR / "invalid_V3"
        if inv_dir.is_dir():
            invalid_files = [f"invalid_V3/{p.name}" for p in sorted(inv_dir.glob("*.csv"))]
        return Response({
            "active_version": active.version,
            "snapshots": snaps,
            "active_fields": fields,
            "available_folders": packs,
            "invalid_samples": invalid_files,
        })


class PolicyValidate(Supervisor):
    def post(self, request):
        try:
            version, files, label = _bundle_from_request(request)
            res = policy_updates.validate_bundle(version, files)
            res.pop("parsed", None)
            res["source_label"] = label
            return Response(res, status=200 if res["valid"] else 422)
        except policy_updates.PolicyUpdateError as exc:
            return Response({"valid": False, "error": exc.message, "errors": exc.errors}, status=exc.status)


class PolicyActivate(Supervisor):
    def post(self, request):
        access = Access(request)
        try:
            version, files, label = _bundle_from_request(request)
            res = policy_updates.activate_bundle(version, files, actor=access.label, source_label=label)
            return Response(res, status=200)
        except policy_updates.PolicyUpdateError as exc:
            return Response({"error": exc.message, "errors": exc.errors}, status=exc.status)


class PolicyEvaluate(Supervisor):
    def get(self, request, version):
        try:
            raw_lim = request.query_params.get("limit", "200")
            limit = None if raw_lim == "all" else max(1, min(int(raw_lim), 8000))
            return Response(policy_updates.evaluate_policy_cases_csv(version, limit=limit))
        except policy_updates.PolicyUpdateError as exc:
            return Response({"error": exc.message}, status=exc.status)
        except ValueError:
            return Response({"error": "Invalid limit parameter."}, status=400)


class CitizenAnswers(Public):
    """Citizen supplies answers to missing or invalid dynamic schema fields (keeps same case ID & age)."""

    def post(self, request, ref):
        g = _own_or_404(request, ref)
        submitted = request.data.get("answers")
        if not isinstance(submitted, dict):
            return Response({"error": "Provide an 'answers' JSON object."}, status=400)
        snap = policy_updates.active_snapshot()
        merged = dict(g.answers or {})
        merged.update(submitted)
        if not g.category_id:
            return Response({"error": "Category not yet determined."}, status=409)
        local_sub = timezone.localtime(g.created_at).date()
        rule = policy_updates.resolve_rule(snap, g.category_id, g.taluka, local_sub, merged)
        # Keep only valid answers; preserve previous valid values if new input was invalid
        pcat = snap.categories.filter(category_id=g.category_id).first()
        req = list(pcat.required_fields or []) if pcat else []
        fdefs = {f.field_id: f for f in snap.fields.all()}
        accepted = {}
        invalid = {}
        for k, v in submitted.items():
            if k in fdefs:
                ok, err = policy_updates.validate_answer_value(fdefs[k], v)
                if ok:
                    accepted[k] = v
                else:
                    invalid[k] = err
        updated_answers = dict(g.answers or {})
        updated_answers.update(accepted)
        missing, rem_invalid, _ = policy_updates.validate_answers(snap, req, updated_answers)
        g.answers = updated_answers
        g.missing_details = missing
        g.invalid_fields = {**rem_invalid, **invalid}
        if not g.missing_details and not g.invalid_fields and g.status != "RESOLVED_PENDING":
            g.awaiting_citizen_since = None
        g.save(update_fields=["answers", "missing_details", "invalid_fields", "awaiting_citizen_since"])
        actions.audit(
            action="citizen_answers_submitted", target=g.reference_no, actor="CITIZEN",
            reasoning=f"Accepted {sorted(accepted.keys())}; remaining missing={missing}, invalid={list(g.invalid_fields.keys())}",
            payload={"accepted": sorted(accepted.keys()), "missing": missing, "invalid": g.invalid_fields},
        )
        actions.add_event(g, "CITIZEN", "answers", f"Provided additional detail(s): {', '.join(accepted.keys())}" if accepted else "Attempted follow-up answers (validation errors remain)")
        status_code = 200 if not invalid else 422
        return Response({
            "tracking": chat.tracking_view(g, lang_of(request)),
            "accepted": accepted,
            "missing_fields": missing,
            "invalid_fields": g.invalid_fields,
            "field_prompts": rule["field_prompts"],
        }, status=status_code)


# --- E2: Security / prompt-injection block log ----------------------------------------------------
class SecurityBlocks(Supervisor):
    def get(self, request):
        qs = AuditLog.objects.filter(
            action__in=["unauthorized_action_blocked", "retrieved_injection_blocked"]
        ).order_by("-timestamp", "-id")[:100]
        return Response({"blocks": [audit_row(a) for a in qs]})


# --- E3: Task dependencies & hand-off loops -------------------------------------------------------
class GrievanceTasks(Officer):
    def get(self, request, ref):
        _, g = _visible_or_404(request, ref)
        rows = [tasks.serialize_task(t) for t in g.tasks.prefetch_related("prerequisites", "transfers").select_related("department")]
        can_close, blockers = tasks.can_close_grievance(g)
        return Response({"reference_no": g.reference_no, "tasks": rows, "can_close": can_close, "blocking_tasks": blockers})

    def post(self, request, ref):
        access, g = _visible_or_404(request, ref)
        try:
            if request.data.get("preset") == "burst_pipe":
                created = tasks.create_burst_pipe_plan(g, actor=access.label)
            else:
                specs = request.data.get("tasks") or []
                created = tasks.create_task_plan(g, specs, actor=access.label)
            return Response({
                "reference_no": g.reference_no,
                "tasks": [tasks.serialize_task(t) for t in created],
            }, status=201)
        except tasks.TaskError as exc:
            return Response({"error": exc.message}, status=exc.status)


def _visible_task(request, task_id: int):
    task = get_object_or_404(
        GrievanceTask.objects.select_related("grievance", "department").prefetch_related("prerequisites", "transfers"),
        pk=task_id,
    )
    access = Access(request)
    if not access.can_see(task.grievance):
        from django.http import Http404
        raise Http404
    return access, task


class TaskStart(Officer):
    def post(self, request, task_id):
        access, task = _visible_task(request, task_id)
        try:
            tasks.start_task(task, actor=access.label)
            task.refresh_from_db()
            return Response(tasks.serialize_task(task))
        except tasks.TaskError as exc:
            return Response({"error": exc.message}, status=exc.status)


class TaskComplete(Officer):
    def post(self, request, task_id):
        access, task = _visible_task(request, task_id)
        try:
            _, unlocked = tasks.complete_task(task, actor=access.label, note=str(request.data.get("note") or ""))
            task.refresh_from_db()
            return Response({"task": tasks.serialize_task(task), "unlocked": unlocked})
        except tasks.TaskError as exc:
            return Response({"error": exc.message}, status=exc.status)


class TaskTransferView(Officer):
    def post(self, request, task_id):
        access, task = _visible_task(request, task_id)
        dept = get_object_or_404(Department, department_id=request.data.get("department_id"))
        try:
            result = tasks.transfer_task(
                task,
                dept,
                actor=access.label,
                reason=str(request.data.get("reason") or ""),
                milestone_progress=bool(request.data.get("milestone_progress", False)),
            )
            task.refresh_from_db()
            result["task"] = tasks.serialize_task(task)
            return Response(result, status=409 if result["loop_detected"] else 200)
        except tasks.TaskError as exc:
            return Response({"error": exc.message}, status=exc.status)


class TaskResume(Supervisor):
    def post(self, request, task_id):
        access, task = _visible_task(request, task_id)
        try:
            tasks.resume_task(task, actor=access.label, reason=str(request.data.get("reason") or ""))
            task.refresh_from_db()
            return Response(tasks.serialize_task(task))
        except tasks.TaskError as exc:
            return Response({"error": exc.message}, status=exc.status)


# --- E4: Independent photo evidence review --------------------------------------------------------
class PhotoReview(Officer):
    def post(self, request, att_id):
        access = Access(request)
        att = get_object_or_404(Attachment.objects.select_related("grievance"), pk=att_id)
        if not access.can_see(att.grievance):
            from django.http import Http404
            raise Http404
        try:
            photos.review_evidence(
                att,
                decision=str(request.data.get("decision") or ""),
                note=str(request.data.get("note") or ""),
                reviewer=access.user,
                reviewer_name=access.label,
            )
            return Response(photos.view(att, staff=True))
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=403)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=422)
        except photos.PhotoError as exc:
            return Response({"error": exc.text(lang_of(request))}, status=exc.status)


# --- E5: Saved drafts & silent-citizen reminders --------------------------------------------------
class Drafts(Public):
    def get(self, request):
        if err := filer_error(request):
            return refuse(request, *err)
        ok = continuity.owner_key_for(request)
        qs = GrievanceDraft.objects.filter(owner_key=ok, submitted_grievance__isnull=True).order_by("-updated_at")[:10]
        return Response({
            "drafts": [
                {
                    "draft_id": str(d.draft_id),
                    "language": d.language,
                    "payload": d.payload,
                    "updated_at": d.updated_at.isoformat(),
                }
                for d in qs
            ]
        })

    def post(self, request):
        if err := filer_error(request):
            return refuse(request, *err)
        ok = continuity.owner_key_for(request)
        payload = request.data.get("payload")
        if not isinstance(payload, dict):
            return Response({"error": "Provide a 'payload' object."}, status=400)
        d = continuity.save_draft(
            ok,
            payload,
            citizen=request.user if request.user.is_authenticated else None,
            language=str(request.data.get("language") or lang_of(request))[:4],
            draft_id=str(request.data.get("draft_id") or "") or None,
        )
        return Response({
            "draft_id": str(d.draft_id),
            "language": d.language,
            "payload": d.payload,
            "updated_at": d.updated_at.isoformat(),
        }, status=201)


class DraftDelete(Public):
    def delete(self, request, draft_id):
        if err := filer_error(request):
            return refuse(request, *err)
        ok = continuity.owner_key_for(request)
        deleted, _ = GrievanceDraft.objects.filter(draft_id=draft_id, owner_key=ok).delete()
        if not deleted:
            return Response({"error": "Draft not found."}, status=404)
        return Response({"deleted": draft_id})


class ContinuityCheck(Supervisor):
    def post(self, request):
        now = _parse_iso(request.data.get("now"))
        hours = int(request.data.get("reminder_after_hours") or continuity.REMINDER_AFTER_HOURS)
        return Response(continuity.check_silent_citizens(now=now, reminder_after_hours=hours))


# --- E6: Recurring hotspots & preventive inspection proposals -------------------------------------
class HotspotRecurrence(Officer):
    def get(self, request):
        min_gap = int(request.query_params.get("min_gap_days") or hotspots.MIN_RECURRENCE_GAP_DAYS)
        results = hotspots.detect_live_hotspots(persist=True, min_gap_days=max(1, min_gap))
        return Response({"hotspots": results, "min_gap_days": min_gap})


class HotspotCompare(Officer):
    def post(self, request):
        records = request.data.get("records")
        if not records:
            return Response(hotspots.demo_compare())
        if not isinstance(records, list):
            return Response({"error": "'records' must be a list of report objects."}, status=400)
        min_gap = int(request.data.get("min_gap_days") or hotspots.MIN_RECURRENCE_GAP_DAYS)
        return Response({"results": hotspots.analyze_records(records, min_gap_days=max(1, min_gap))})


class HotspotProposalReview(Officer):
    def post(self, request, proposal_id):
        access = Access(request)
        prop = get_object_or_404(InspectionProposal, pk=proposal_id)
        try:
            hotspots.review_proposal(
                prop,
                decision=str(request.data.get("decision") or ""),
                reason=str(request.data.get("reason") or ""),
                actor_user=access.user,
                actor_name=access.label,
            )
            return Response({
                "id": prop.pk,
                "cluster_key": prop.cluster_key,
                "status": prop.status,
                "review_reason": prop.review_reason,
                "reviewed_at": prop.reviewed_at.isoformat() if prop.reviewed_at else None,
            })
        except ValueError as exc:
            return Response({"error": str(exc)}, status=422)


# --- E7: Reopening, escalation ladder & simulated clock -------------------------------------------
class GrievanceEscalations(Officer):
    def get(self, request, ref):
        _, g = _visible_or_404(request, ref)
        rows = [escalation.serialize_escalation(e) for e in g.escalations.all()]
        return Response({
            "reference_no": g.reference_no,
            "original_created_at": g.created_at.isoformat(),
            "original_due_at": g.due_at.isoformat() if g.due_at else None,
            "escalation_level": g.escalation_level,
            "escalation_level_label": escalation.LEVEL_NAMES.get(g.escalation_level, str(g.escalation_level)),
            "supervisor_hours": g.escalation_supervisor_hours,
            "senior_hours": g.escalation_senior_hours,
            "escalation_due_at": g.escalation_due_at.isoformat() if g.escalation_due_at else None,
            "needs_human_intervention": g.needs_human_intervention,
            "escalations": rows,
        })


class DemoAdvance(Supervisor):
    """Advance a simulated clock to demonstrate E7 escalations and E5 silent reminders idempotently."""

    def post(self, request):
        now = _parse_iso(request.data.get("now"))
        if now is None:
            hours = float(request.data.get("hours") or 0)
            days = float(request.data.get("days") or 0)
            now = timezone.now() + timedelta(hours=hours, days=days)
        ref = str(request.data.get("reference_no") or "").strip().upper() or None
        esc_res = escalation.check_missed_deadlines(now=now, reference_no=ref)
        rem_res = continuity.check_silent_citizens(now=now)
        return Response({"clock": now.isoformat(), "escalation": esc_res, "reminders": rem_res})
