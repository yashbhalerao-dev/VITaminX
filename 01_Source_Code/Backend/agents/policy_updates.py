"""Extension E1: Live versioned policy and schema updates (V1 -> V2 -> V3 -> V4).

Supports validating and activating complete replacement policy snapshots while the app runs,
without restarts, code changes, or citizen refiling:
  * BOM-aware UTF-8 CSV parsing by header names, strict True/False booleans, string keys.
  * Full pre-activation validation (duplicate keys, broken dept/cat/field references, nonpositive SLAs,
    invalid types/constraints/evidence modes/escalation windows, unsafe protected-category automation).
  * Rejects the entire update on any error with file, line number, key, and cause (no PII).
  * Sequential version order and content digest for idempotent replay (never creates duplicate work orders).
  * Re-evaluates every open case (including overdue) under one consistent snapshot while preserving
    case ID, original submission date, history, previous valid answers, and escalation level.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import Category, Department, LocalRule, PolicyCategory, PolicyDepartment, PolicyFieldDef, PolicySnapshot
from grievances.models import OPEN_STATUSES, Grievance, PolicyCaseDecision, WorkOrder

from . import actions, places

POLICY_PACK_DIR = Path(settings.DATABASE_DIR) / "HackFusion_Policy_Updates"
VALID_FIELD_TYPES = {"text", "integer", "boolean", "enum"}
VALID_EVIDENCE_MODES = {"before_after", "officer_note"}
VALID_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
VERSION_RE = re.compile(r"^V(\d+)$", re.I)
RANGE_RE = re.compile(r"^(\d+)\.\.(\d+)$")
PAIR_RE = re.compile(r"^(\d+)\|(\d+)$")

REQUIRED_COLS = {
    "department_directory.csv": {
        "department_id", "department_name", "service_scope", "mock_webhook_id", "is_real_contact",
    },
    "grievance_category_master.csv": {
        "category_id", "category", "subcategory", "responsible_department_id", "default_assignee",
        "sla_days", "sensitive", "identity_hiding", "default_priority", "auto_resolution_allowed",
    },
    "local_rules.csv": {"category_id", "taluka", "department_id", "sla_days", "require_review"},
    "fields.csv": {"field_id", "prompt", "type", "constraint"},
}


class PolicyUpdateError(Exception):
    def __init__(self, message: str, errors: list[dict] | None = None, status: int = 422):
        super().__init__(message)
        self.message = message
        self.errors = errors or []
        self.status = status


def _err(file: str, line: int | None, key: str, cause: str) -> dict:
    return {"file": file, "line": line, "key": key, "cause": cause}


def _parse_version(version: str) -> tuple[str, int]:
    v = (version or "").strip().upper()
    m = VERSION_RE.match(v)
    if not m:
        raise PolicyUpdateError(f"Invalid policy version {version!r}. Expected format V1, V2, V3, V4.", status=422)
    return f"V{int(m.group(1))}", int(m.group(1))


def _strict_bool(value: str, file: str, line: int, key: str, col: str, errors: list[dict]) -> bool | None:
    s = (value or "").strip()
    if s == "True":
        return True
    if s == "False":
        return False
    errors.append(_err(file, line, key, f"{col} must be strictly 'True' or 'False' (got {s!r})"))
    return None


def _strict_pos_int(value: str, file: str, line: int, key: str, col: str, errors: list[dict]) -> int | None:
    s = (value or "").strip()
    if not re.fullmatch(r"-?\d+", s):
        errors.append(_err(file, line, key, f"{col} must be an integer (got {s!r})"))
        return None
    n = int(s)
    if n <= 0:
        errors.append(_err(file, line, key, f"{col} must be a positive integer (got {n})"))
        return None
    return n


def _decode_csv(raw_bytes: bytes | str, filename: str, errors: list[dict]) -> tuple[list[str], list[tuple[int, dict]]]:
    try:
        text = raw_bytes.decode("utf-8-sig") if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes.lstrip("\ufeff")
    except UnicodeDecodeError:
        errors.append(_err(filename, 1, "", "File is not valid UTF-8"))
        return [], []
    reader = csv.DictReader(io.StringIO(text, newline=""))
    headers = [h.strip() for h in (reader.fieldnames or [])]
    missing = sorted(REQUIRED_COLS[filename] - set(headers))
    if missing:
        errors.append(_err(filename, 1, "", f"Missing required columns: {', '.join(missing)}"))
        return headers, []
    rows = []
    for line_no, row in enumerate(reader, start=2):
        # Skip completely empty trailing lines
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        cleaned = {k.strip(): (v if isinstance(v, str) else "") for k, v in row.items() if k is not None}
        rows.append((line_no, cleaned))
    return headers, rows


def bundle_digest(files: dict[str, bytes | str]) -> str:
    h = hashlib.sha256()
    for name in sorted(REQUIRED_COLS):
        raw = files.get(name, b"")
        data = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
        # Strip BOM for stable digest across editors
        if data.startswith(b"\xef\xbb\xbf"):
            data = data[3:]
        h.update(name.encode("utf-8") + b"\0" + data.replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def load_folder_files(folder: str | Path) -> dict[str, bytes]:
    path = Path(folder).resolve()
    if not path.is_dir():
        raise PolicyUpdateError(f"Policy folder not found: {folder}", status=404)
    out = {}
    for name in REQUIRED_COLS:
        fp = path / name
        if not fp.is_file():
            raise PolicyUpdateError(f"Missing required file in snapshot folder: {name}", status=422)
        out[name] = fp.read_bytes()
    return out


def safe_pack_folder(name: str) -> Path:
    """Resolve a folder name safely inside HackFusion_Policy_Updates/ (prevents path traversal)."""
    base = POLICY_PACK_DIR.resolve()
    candidate = (base / name).resolve()
    if candidate != base and base not in candidate.parents:
        raise PolicyUpdateError("Invalid policy folder path.", status=400)
    if not candidate.is_dir():
        raise PolicyUpdateError(f"Policy folder {name!r} not found in HackFusion_Policy_Updates/.", status=404)
    return candidate


def validate_bundle(version: str, files: dict[str, bytes | str]) -> dict:
    """Validate all four CSV files together. Never writes to the DB."""
    norm_ver, seq = _parse_version(version)
    errors: list[dict] = []
    for name in REQUIRED_COLS:
        if name not in files or not files[name]:
            errors.append(_err(name, 1, "", f"Missing required file {name}"))
    if errors:
        return {"valid": False, "version": norm_ver, "seq": seq, "digest": "", "errors": errors, "counts": {}, "parsed": None}

    digest = bundle_digest(files)

    # 1. departments
    _, d_rows = _decode_csv(files["department_directory.csv"], "department_directory.csv", errors)
    dept_ids: set[str] = set()
    depts: list[dict] = []
    for ln, r in d_rows:
        did = r["department_id"].strip()
        if not did:
            errors.append(_err("department_directory.csv", ln, "", "department_id is empty"))
            continue
        if did in dept_ids:
            errors.append(_err("department_directory.csv", ln, did, f"Line {ln} repeats department_id {did}"))
            continue
        is_real = _strict_bool(r["is_real_contact"], "department_directory.csv", ln, did, "is_real_contact", errors)
        dept_ids.add(did)
        depts.append({
            "department_id": did,
            "name": r["department_name"].strip(),
            "service_scope": r.get("service_scope", "").strip(),
            "jurisdiction_type": r.get("jurisdiction_type", "").strip(),
            "jurisdiction_mapping": r.get("jurisdiction_mapping", "").strip(),
            "contact_email_demo": r.get("contact_email_demo", "").strip(),
            "contact_channel": r.get("contact_channel", "").strip(),
            "mock_webhook_id": r.get("mock_webhook_id", "").strip(),
            "is_real_contact": bool(is_real),
            "notes": r.get("notes", "").strip(),
        })

    # 2. dynamic fields
    _, f_rows = _decode_csv(files["fields.csv"], "fields.csv", errors)
    field_ids: set[str] = set()
    fields: list[dict] = []
    for idx, (ln, r) in enumerate(f_rows):
        fid = r["field_id"].strip()
        if not fid:
            errors.append(_err("fields.csv", ln, "", "field_id is empty"))
            continue
        if fid in field_ids:
            errors.append(_err("fields.csv", ln, fid, f"Line {ln} repeats field_id {fid}"))
            continue
        ftype = r["type"].strip().lower()
        constraint = r.get("constraint", "").strip()
        prompt = r.get("prompt", "").strip()
        if not prompt:
            errors.append(_err("fields.csv", ln, fid, "prompt must be non-empty"))
        if ftype not in VALID_FIELD_TYPES:
            errors.append(_err("fields.csv", ln, fid, f"Invalid field type {ftype!r}; expected one of {sorted(VALID_FIELD_TYPES)}"))
        elif ftype == "integer":
            m = RANGE_RE.match(constraint)
            if not m or int(m.group(1)) > int(m.group(2)):
                errors.append(_err("fields.csv", ln, fid, f"Invalid integer constraint {constraint!r}; expected a..b with a <= b"))
        elif ftype == "enum":
            choices = [c.strip() for c in constraint.split("|") if c.strip()]
            if not choices:
                errors.append(_err("fields.csv", ln, fid, "enum field must list pipe-separated choices in constraint"))
        field_ids.add(fid)
        fields.append({"field_id": fid, "prompt": prompt, "field_type": ftype, "constraint": constraint, "seq": idx})

    # 3. categories
    c_headers, c_rows = _decode_csv(files["grievance_category_master.csv"], "grievance_category_master.csv", errors)
    has_req_fields = "required_fields" in c_headers
    has_ev_mode = "evidence_mode" in c_headers
    has_esc_hours = "escalation_hours" in c_headers
    cat_ids: set[str] = set()
    cats: list[dict] = []
    for ln, r in c_rows:
        cid = r["category_id"].strip()
        if not cid:
            errors.append(_err("grievance_category_master.csv", ln, "", "category_id is empty"))
            continue
        if cid in cat_ids:
            errors.append(_err("grievance_category_master.csv", ln, cid, f"Line {ln} repeats category_id {cid}"))
            continue
        did = r["responsible_department_id"].strip()
        if did not in dept_ids:
            errors.append(_err("grievance_category_master.csv", ln, cid, f"Category {cid} refers to unknown department {did}"))
        sla = _strict_pos_int(r["sla_days"], "grievance_category_master.csv", ln, cid, "sla_days", errors)
        sens = _strict_bool(r["sensitive"], "grievance_category_master.csv", ln, cid, "sensitive", errors)
        idh = _strict_bool(r["identity_hiding"], "grievance_category_master.csv", ln, cid, "identity_hiding", errors)
        auto_ok = _strict_bool(r["auto_resolution_allowed"], "grievance_category_master.csv", ln, cid, "auto_resolution_allowed", errors)
        prio = r["default_priority"].strip().upper()
        if prio not in VALID_PRIORITIES:
            errors.append(_err("grievance_category_master.csv", ln, cid, f"Invalid default_priority {prio!r}"))
        if (sens is True or idh is True) and auto_ok is True:
            errors.append(_err(
                "grievance_category_master.csv", ln, cid,
                f"Unsafe automation: protected category {cid} (sensitive={sens}, identity_hiding={idh}) cannot set auto_resolution_allowed=True",
            ))

        req_list: list[str] = []
        if has_req_fields and r.get("required_fields", "").strip():
            for fid in [x.strip() for x in r["required_fields"].split("|") if x.strip()]:
                if fid not in field_ids:
                    errors.append(_err(
                        "grievance_category_master.csv", ln, cid,
                        f"Category {cid} requires unknown field {fid}",
                    ))
                else:
                    req_list.append(fid)

        ev_mode = ""
        if has_ev_mode:
            ev_mode = r.get("evidence_mode", "").strip()
            if ev_mode not in VALID_EVIDENCE_MODES:
                errors.append(_err(
                    "grievance_category_master.csv", ln, cid,
                    f"Invalid evidence_mode {ev_mode!r}; expected one of {sorted(VALID_EVIDENCE_MODES)}",
                ))

        sup_h, sen_h = 24, 12
        if has_esc_hours:
            raw_esc = r.get("escalation_hours", "").strip()
            m = PAIR_RE.match(raw_esc)
            if not m or int(m.group(1)) <= 0 or int(m.group(2)) <= 0:
                errors.append(_err(
                    "grievance_category_master.csv", ln, cid,
                    f"Invalid escalation_hours {raw_esc!r}; expected positive 'supervisor|senior' integer pair",
                ))
            else:
                sup_h, sen_h = int(m.group(1)), int(m.group(2))

        cat_ids.add(cid)
        cats.append({
            "category_id": cid,
            "category": r["category"].strip(),
            "subcategory": r["subcategory"].strip(),
            "department_id": did,
            "responsible_department": r.get("responsible_department", "").strip(),
            "default_assignee": r["default_assignee"].strip(),
            "sla_days": sla or 1,
            "sensitive": bool(sens),
            "identity_hiding": bool(idh),
            "default_priority": prio if prio in VALID_PRIORITIES else "MEDIUM",
            "auto_resolution_allowed": bool(auto_ok),
            "policy_note": r.get("policy_note", "").strip(),
            "required_fields": req_list,
            "evidence_mode": ev_mode,
            "supervisor_hours": sup_h,
            "senior_hours": sen_h,
        })

    # 4. local rules
    _, l_rows = _decode_csv(files["local_rules.csv"], "local_rules.csv", errors)
    seen_pairs: set[tuple[str, str]] = set()
    locals_: list[dict] = []
    for ln, r in l_rows:
        cid = r["category_id"].strip()
        tal = r["taluka"].strip()
        key = f"{cid}:{tal}"
        if (cid, tal) in seen_pairs:
            errors.append(_err("local_rules.csv", ln, key, f"Line {ln} repeats local rule for ({cid}, {tal})"))
            continue
        if cid not in cat_ids:
            errors.append(_err("local_rules.csv", ln, key, f"Local rule references unknown category {cid}"))
        did = r["department_id"].strip()
        if did not in dept_ids:
            errors.append(_err("local_rules.csv", ln, key, f"Local rule references unknown department {did}"))
        sla = _strict_pos_int(r["sla_days"], "local_rules.csv", ln, key, "sla_days", errors)
        req_rev = _strict_bool(r["require_review"], "local_rules.csv", ln, key, "require_review", errors)
        seen_pairs.add((cid, tal))
        locals_.append({
            "category_id": cid,
            "taluka": tal,
            "department_id": did,
            "sla_days": sla or 1,
            "require_review": bool(req_rev),
        })

    counts = {
        "departments": len(depts),
        "categories": len(cats),
        "local_rules": len(locals_),
        "fields": len(fields),
    }
    return {
        "valid": len(errors) == 0,
        "version": norm_ver,
        "seq": seq,
        "digest": digest,
        "errors": errors,
        "counts": counts,
        "parsed": None if errors else {"departments": depts, "categories": cats, "local_rules": locals_, "fields": fields},
    }


def validate_answer_value(field_def: dict | PolicyFieldDef, value) -> tuple[bool, str]:
    """Validate one dynamic field answer strictly according to README rules."""
    ftype = field_def.field_type if hasattr(field_def, "field_type") else field_def["type"]
    constraint = field_def.constraint if hasattr(field_def, "constraint") else field_def.get("constraint", "")
    if ftype == "text":
        if isinstance(value, str) and value.strip():
            return True, ""
        return False, "must be non-empty text"
    if ftype == "boolean":
        if isinstance(value, bool):
            return True, ""
        return False, "must be a JSON boolean (true or false)"
    if ftype == "integer":
        if type(value) is not int:  # excludes bool (subclass of int), float, and str
            return False, f"must be a whole JSON integer in {constraint}"
        m = RANGE_RE.match(constraint or "")
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if not (lo <= value <= hi):
                return False, f"must be an integer between {lo} and {hi} inclusive (got {value})"
        return True, ""
    if ftype == "enum":
        choices = [c.strip() for c in (constraint or "").split("|") if c.strip()]
        if isinstance(value, str) and value in choices:
            return True, ""
        return False, f"must be one of: {', '.join(choices)}"
    return False, f"unknown field type {ftype!r}"


def validate_answers(snapshot: PolicySnapshot, required_fields: list[str], answers: dict | None) -> tuple[list[str], dict[str, str], dict]:
    """Check required fields against active PolicyFieldDef rows.

    Returns (missing_fields, invalid_fields, valid_answers_subset).
    """
    ans = answers if isinstance(answers, dict) else {}
    fdefs = {f.field_id: f for f in snapshot.fields.all()}
    missing: list[str] = []
    invalid: dict[str, str] = {}
    valid_keep: dict = {}
    for fid in required_fields or []:
        fdef = fdefs.get(fid)
        if not fdef:
            continue
        if fid not in ans or ans[fid] is None:
            missing.append(fid)
            continue
        ok, err = validate_answer_value(fdef, ans[fid])
        if ok:
            valid_keep[fid] = ans[fid]
        else:
            invalid[fid] = err
    return missing, invalid, valid_keep


def bootstrap_v1() -> PolicySnapshot:
    """Create the initial V1 snapshot from the current Category & Department tables if none exist."""
    existing = PolicySnapshot.objects.filter(version="V1").first()
    if existing:
        return existing
    with transaction.atomic():
        snap = PolicySnapshot.objects.create(
            version="V1",
            seq=1,
            digest=hashlib.sha256(b"V1-bootstrap").hexdigest(),
            status="ACTIVE",
            is_active=True,
            source_label="data/seed (initial V1)",
            activated_by="SYSTEM",
            activated_at=timezone.now(),
            summary={
                "departments": Department.objects.count(),
                "categories": Category.objects.count(),
                "local_rules": 0,
                "fields": 0,
            },
        )
        PolicyDepartment.objects.bulk_create([
            PolicyDepartment(
                snapshot=snap, department_id=d.department_id, name=d.name, service_scope=d.service_scope,
                jurisdiction_type=d.jurisdiction_type, jurisdiction_mapping=d.jurisdiction_mapping,
                contact_email_demo=d.contact_email_demo, contact_channel=d.contact_channel,
                mock_webhook_id=d.mock_webhook_id, is_real_contact=d.is_real_contact, notes=d.notes,
            ) for d in Department.objects.all()
        ])
        PolicyCategory.objects.bulk_create([
            PolicyCategory(
                snapshot=snap, category_id=c.category_id, category=c.category, subcategory=c.subcategory,
                department_id=c.department_id, responsible_department=c.department.name if c.department_id else "",
                default_assignee=c.default_assignee, sla_days=c.sla_days, sensitive=c.sensitive,
                identity_hiding=c.identity_hiding, default_priority=c.default_priority,
                auto_resolution_allowed=c.auto_resolution_allowed, policy_note=c.policy_note,
                required_fields=[], evidence_mode="", supervisor_hours=24, senior_hours=12,
            ) for c in Category.objects.select_related("department")
        ])
        return snap


def active_snapshot() -> PolicySnapshot:
    snap = PolicySnapshot.objects.filter(is_active=True).order_by("-seq").first()
    return snap or bootstrap_v1()


def resolve_rule(snapshot: PolicySnapshot, category_id: str, taluka: str, submitted_on: date, answers: dict | None = None) -> dict:
    """Pure resolution of policy for one (category_id, taluka, submitted_on, answers) under a snapshot."""
    pcat = PolicyCategory.objects.filter(snapshot=snapshot, category_id=category_id).first()
    if pcat is None:
        raise PolicyUpdateError(f"Category {category_id} not found in snapshot {snapshot.version}", status=404)
    local = LocalRule.objects.filter(snapshot=snapshot, category_id=category_id, taluka=(taluka or "").strip()).first()

    if local:
        dept_id = local.department_id
        sla_days = local.sla_days
        local_review = bool(local.require_review)
        local_applied = True
    else:
        dept_id = pcat.department_id
        sla_days = pcat.sla_days
        local_review = False
        local_applied = False

    pdept = PolicyDepartment.objects.filter(snapshot=snapshot, department_id=dept_id).first()
    dept_name = pdept.name if pdept else pcat.responsible_department
    assignee = f"{dept_name} - Duty Officer (Demo)" if local_applied else pcat.default_assignee
    webhook = pdept.mock_webhook_id if pdept else ""

    master_review = bool(pcat.sensitive or pcat.identity_hiding or (not pcat.auto_resolution_allowed))
    requires_review = master_review or local_review  # local False can NEVER clear master protections
    identity_hiding = bool(pcat.identity_hiding)
    due_on = submitted_on + timedelta(days=sla_days)

    missing, invalid, _ = validate_answers(snapshot, pcat.required_fields, answers)
    fdefs = {f.field_id: {"field_id": f.field_id, "prompt": f.prompt, "type": f.field_type, "constraint": f.constraint}
             for f in snapshot.fields.all()}
    return {
        "version": snapshot.version,
        "category_id": category_id,
        "taluka": taluka,
        "department_id": dept_id,
        "department_name": dept_name,
        "assignee": assignee,
        "mock_webhook_id": webhook,
        "sla_days": sla_days,
        "submitted_on": submitted_on.isoformat(),
        "due_on": due_on.isoformat(),
        "sensitive": bool(pcat.sensitive),
        "identity_hiding": identity_hiding,
        "auto_resolution_allowed": bool(pcat.auto_resolution_allowed),
        "local_rule_applied": local_applied,
        "local_require_review": local_review,
        "requires_human_review": requires_review,
        "required_fields": list(pcat.required_fields or []),
        "missing_fields": missing,
        "invalid_fields": invalid,
        "field_prompts": {fid: fdefs[fid] for fid in (missing + list(invalid.keys())) if fid in fdefs},
        "evidence_mode": pcat.evidence_mode,
        "supervisor_hours": pcat.supervisor_hours,
        "senior_hours": pcat.senior_hours,
        "escalation_hours": f"{pcat.supervisor_hours}|{pcat.senior_hours}",
    }


def _reassess_open_cases(snap: PolicySnapshot, actor: str) -> list[dict]:
    """Re-evaluate every open grievance (including overdue) under the newly activated snapshot."""
    changes: list[dict] = []
    open_cases = Grievance.objects.filter(status__in=OPEN_STATUSES).select_related("category", "department")
    for g in open_cases:
        if not g.category_id:
            continue
        pcat = PolicyCategory.objects.filter(snapshot=snap, category_id=g.category_id).first()
        if not pcat:
            continue
        local_sub_dt = timezone.localtime(g.created_at)
        rule = resolve_rule(snap, g.category_id, g.taluka, local_sub_dt.date(), g.answers)

        old_version = g.policy_version
        old_dept_id = g.department_id
        old_due = g.due_at
        old_review = g.requires_human_review
        old_missing = list(g.missing_details or [])

        # Due date counts from ORIGINAL local submission date + effective SLA calendar days
        new_due = local_sub_dt + timedelta(days=rule["sla_days"])
        # Preserve prior safety escalations (e.g. sensitive safety-net triggers or critical urgency)
        safety_hold = bool(g.sensitive or g.identity_hiding or g.urgency == "CRITICAL")
        new_review = bool(rule["requires_human_review"] or safety_hold)
        new_identity = bool(rule["identity_hiding"] or g.identity_hiding)
        new_dept = Department.objects.filter(department_id=rule["department_id"]).first() or g.department

        g.policy_version = snap.version
        g.department = new_dept
        g.assignee = rule["assignee"]
        g.due_at = new_due
        g.requires_human_review = new_review
        g.identity_hiding = new_identity
        g.evidence_mode = rule["evidence_mode"]
        g.escalation_supervisor_hours = rule["supervisor_hours"]
        g.escalation_senior_hours = rule["senior_hours"]
        g.missing_details = rule["missing_fields"]
        g.invalid_fields = rule["invalid_fields"]
        if rule["missing_fields"] or rule["invalid_fields"]:
            if not g.awaiting_citizen_since:
                g.awaiting_citizen_since = timezone.now()
        # Note: escalation_level, created_at, reference_no, answers, and history are PRESERVED!
        g.save(update_fields=[
            "policy_version", "department", "assignee", "due_at",
            "requires_human_review", "identity_hiding", "evidence_mode",
            "escalation_supervisor_hours", "escalation_senior_hours",
            "missing_details", "invalid_fields", "awaiting_citizen_since",
        ])

        summary = (
            f"Policy {snap.version}: {rule['category_id']} @ {g.taluka or '-'} -> "
            f"{rule['department_id']} ({rule['sla_days']}d, due {rule['due_on']}), "
            f"review={new_review}, local_rule={rule['local_rule_applied']}, "
            f"evidence={rule['evidence_mode'] or 'original'}, esc={rule['escalation_hours']}"
        )
        PolicyCaseDecision.objects.create(
            grievance=g,
            snapshot_version=snap.version,
            rule_summary=summary,
            department_id=rule["department_id"],
            assignee=rule["assignee"],
            sla_days=rule["sla_days"],
            due_at=new_due,
            requires_human_review=new_review,
            identity_hiding=new_identity,
            local_rule_applied=rule["local_rule_applied"],
            missing_fields=rule["missing_fields"],
            invalid_fields=rule["invalid_fields"],
            evidence_mode=rule["evidence_mode"],
            escalation_hours=rule["escalation_hours"],
            reason=f"Re-evaluated on activation of {snap.version} by {actor}",
        )

        changed_dept = old_dept_id != rule["department_id"]
        changed_due = old_due != new_due
        changed_fields = old_missing != rule["missing_fields"] or bool(rule["invalid_fields"])
        if changed_dept or changed_due:
            # Amend stale unsent queued work orders; create at most ONE amendment per (grievance, version)
            WorkOrder.objects.filter(grievance=g, status="QUEUED").update(status="SUPERSEDED")
            amend_key = f"POLICY_AMEND:{snap.version}"
            already = WorkOrder.objects.filter(grievance=g, kind="POLICY_AMEND", payload__policy_version=snap.version).exists()
            if not already and new_dept:
                wo = WorkOrder.objects.create(
                    grievance=g,
                    department=new_dept,
                    kind="POLICY_AMEND",
                    mock_webhook_id=new_dept.mock_webhook_id,
                    payload={
                        "event": "grievance.policy_amend",
                        "policy_version": snap.version,
                        "reference_no": g.reference_no,
                        "department_id": new_dept.department_id,
                        "previous_department_id": old_dept_id,
                        "due_at": new_due.isoformat(),
                        "previous_due_at": old_due.isoformat() if old_due else None,
                        "sla_days": rule["sla_days"],
                        "amend_key": amend_key,
                        "note": "SYNTHETIC DEMO PAYLOAD – no real department is contacted",
                    },
                )
                actions.dispatch_webhook(wo)

        notice_parts = [f"Policy updated {old_version} -> {snap.version}."]
        if changed_dept:
            notice_parts.append(f"Department: {old_dept_id} -> {rule['department_id']} ({rule['department_name']}).")
        if changed_due:
            notice_parts.append(f"New deadline: {rule['due_on']} ({rule['sla_days']} days from original submission).")
        if rule["missing_fields"]:
            notice_parts.append(f"Additional detail needed: {', '.join(rule['missing_fields'])}.")
        if rule["invalid_fields"]:
            notice_parts.append(f"Please update invalid detail(s): {', '.join(rule['invalid_fields'].keys())}.")
        if old_review != new_review:
            notice_parts.append(f"Human review required: {'Yes' if new_review else 'No'}.")
        notice = " ".join(notice_parts)
        actions.add_event(g, "SYSTEM", "policy_update", notice)
        actions.audit(
            action="policy_reassessed", target=g.reference_no, actor="SYSTEM", actor_name=actor,
            agent="PolicyAgent", policy_rule=summary, reasoning=notice,
            payload={
                "from_version": old_version, "to_version": snap.version,
                "from_department": old_dept_id, "to_department": rule["department_id"],
                "due_on": rule["due_on"], "missing_fields": rule["missing_fields"],
                "invalid_fields": rule["invalid_fields"], "local_rule": rule["local_rule_applied"],
            },
        )
        changes.append({
            "reference_no": g.reference_no,
            "from_version": old_version,
            "to_version": snap.version,
            "from_department": old_dept_id,
            "to_department": rule["department_id"],
            "department_name": rule["department_name"],
            "old_due_at": old_due.isoformat() if old_due else None,
            "new_due_at": new_due.isoformat(),
            "due_on": rule["due_on"],
            "sla_days": rule["sla_days"],
            "requires_human_review": new_review,
            "local_rule_applied": rule["local_rule_applied"],
            "missing_fields": rule["missing_fields"],
            "invalid_fields": rule["invalid_fields"],
            "evidence_mode": rule["evidence_mode"],
            "escalation_hours": rule["escalation_hours"],
            "changed": changed_dept or changed_due or changed_fields or (old_review != new_review),
        })
    return changes


def activate_bundle(version: str, files: dict[str, bytes | str], *, actor: str = "policy-admin", source_label: str = "") -> dict:
    """Validate and atomically activate a complete policy snapshot, reassessing all open cases."""
    bootstrap_v1()
    norm_ver, seq = _parse_version(version)
    validation = validate_bundle(norm_ver, files)
    if not validation["valid"]:
        first = validation["errors"][0]
        msg = f"Update {norm_ver} rejected ({len(validation['errors'])} error(s)): {first['file']} line {first['line']}: {first['cause']}"
        actions.audit(
            action="policy_update_rejected", actor="HUMAN_OFFICER", actor_name=actor,
            agent="PolicyAgent", reasoning=msg, payload={"version": norm_ver, "errors": validation["errors"][:20]},
        )
        raise PolicyUpdateError(msg, errors=validation["errors"], status=422)

    digest = validation["digest"]
    existing = PolicySnapshot.objects.filter(version=norm_ver).first()
    if existing:
        if existing.digest == digest:
            # Idempotent replay: return prior result without creating duplicate work orders
            return {
                "replayed": True,
                "version": existing.version,
                "digest": existing.digest,
                "status": existing.status,
                "is_active": existing.is_active,
                "counts": existing.summary,
                "impacted_cases": [],
                "message": f"Policy {norm_ver} already applied with identical content; no duplicate work orders created.",
            }
        raise PolicyUpdateError(
            f"Version {norm_ver} already exists with different content (digest mismatch).",
            status=409,
        )

    current = active_snapshot()
    if seq != current.seq + 1:
        raise PolicyUpdateError(
            f"Cannot activate {norm_ver} while {current.version} is active. Versions must be applied sequentially (expected V{current.seq + 1}).",
            status=409,
        )

    parsed = validation["parsed"]
    with transaction.atomic():
        PolicySnapshot.objects.filter(is_active=True).update(is_active=False, status="SUPERSEDED")
        snap = PolicySnapshot.objects.create(
            version=norm_ver,
            seq=seq,
            digest=digest,
            status="ACTIVE",
            is_active=True,
            source_label=source_label or f"snapshot {norm_ver}",
            summary=validation["counts"],
            activated_by=actor,
            activated_at=timezone.now(),
        )
        PolicyDepartment.objects.bulk_create([PolicyDepartment(snapshot=snap, **d) for d in parsed["departments"]])
        PolicyCategory.objects.bulk_create([PolicyCategory(snapshot=snap, **c) for c in parsed["categories"]])
        LocalRule.objects.bulk_create([LocalRule(snapshot=snap, **lr) for lr in parsed["local_rules"]])
        PolicyFieldDef.objects.bulk_create([PolicyFieldDef(snapshot=snap, **f) for f in parsed["fields"]])

        # Upsert live master tables so existing FKs and intake continue seamlessly (never delete old rows!)
        for d in parsed["departments"]:
            Department.objects.update_or_create(
                department_id=d["department_id"],
                defaults={k: v for k, v in d.items() if k != "department_id"},
            )
        for c in parsed["categories"]:
            Category.objects.update_or_create(
                category_id=c["category_id"],
                defaults={
                    "category": c["category"],
                    "subcategory": c["subcategory"],
                    "department_id": c["department_id"],
                    "default_assignee": c["default_assignee"],
                    "sla_days": c["sla_days"],
                    "sensitive": c["sensitive"],
                    "identity_hiding": c["identity_hiding"],
                    "default_priority": c["default_priority"],
                    "auto_resolution_allowed": c["auto_resolution_allowed"],
                    "policy_note": c["policy_note"],
                },
            )
        places.clear_cache()

        impacted = _reassess_open_cases(snap, actor)
        actions.audit(
            action="policy_snapshot_activated", actor="HUMAN_OFFICER", actor_name=actor,
            agent="PolicyAgent", reasoning=f"Activated {norm_ver} (previous: {current.version}); reassessed {len(impacted)} open case(s).",
            payload={"version": norm_ver, "previous": current.version, "digest": digest[:16], "counts": validation["counts"],
                     "reassessed": len(impacted)},
        )
    return {
        "replayed": False,
        "version": snap.version,
        "previous_version": current.version,
        "digest": snap.digest,
        "status": snap.status,
        "is_active": True,
        "counts": validation["counts"],
        "impacted_cases": impacted,
        "message": f"Policy {snap.version} activated live; reassessed {len(impacted)} open case(s).",
    }


def evaluate_policy_cases_csv(version: str, limit: int | None = 200, csv_path: Path | None = None) -> dict:
    """Read-only evaluation harness over HackFusion_Policy_Updates/<V>/policy_cases.csv.

    Never imports policy_cases.csv into the database or RAG index.
    """
    norm_ver, _ = _parse_version(version)
    snap = PolicySnapshot.objects.filter(version=norm_ver).first()
    if not snap:
        raise PolicyUpdateError(f"Snapshot {norm_ver} is not activated.", status=404)
    path = csv_path or (POLICY_PACK_DIR / norm_ver / "policy_cases.csv")
    if not path.is_file():
        raise PolicyUpdateError(f"Evaluation file not found: {path}", status=404)
    results = []
    by_state = {"NEW": 0, "OPEN": 0}
    review_count = 0
    invalid_ans_count = 0
    missing_ans_count = 0
    total = 0
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            total += 1
            if limit is not None and total > limit:
                break
            st = row["state"].strip().upper()
            by_state[st] = by_state.get(st, 0) + 1
            sub = date.fromisoformat(row["submitted_on"].strip())
            try:
                ans = json.loads(row.get("answers_json") or "{}")
            except ValueError:
                ans = {}
            res = resolve_rule(snap, row["category_id"].strip(), row["taluka"].strip(), sub, ans)
            if res["requires_human_review"]:
                review_count += 1
            if res["missing_fields"]:
                missing_ans_count += 1
            if res["invalid_fields"]:
                invalid_ans_count += 1
            if len(results) < 25:
                results.append({"test_id": row["test_id"], "state": st, **res})
    return {
        "version": norm_ver,
        "evaluated": min(total, limit) if limit is not None else total,
        "by_state": by_state,
        "review_required": review_count,
        "missing_answers": missing_ans_count,
        "invalid_answers": invalid_ans_count,
        "sample": results,
    }
