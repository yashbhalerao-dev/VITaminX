"""Conversational intake: a small state machine around the Intake Agent.

collecting  -> user describes the problem (any of Marathi / Hindi / English, text or voice transcript);
               the agent may ask for a missing taluka, then shows a structured draft and asks for a missing village or ward
awaiting_confirm -> citizen edits / confirms the draft (the confirmation gate)
submitted   -> grievance exists; the chat can still answer "status of NVR-2026-000123"
"""
from __future__ import annotations

import re

from core.models import Category
from grievances.models import ChatSession, Grievance, PolicyViolation, Status

from . import actions, escalation, intake, messages, orchestrator, photos, places, policy_updates
from . import timeline as tl
from core import i18n
from .lexicon import detect_sensitive_indicators
from .text import detect_language
from .tracing import Tracer

REF_RE = re.compile(r"^[A-Z]{2,5}-\d{4}-\d{6}-[A-Z0-9]{4}$", re.I)
YES = {"yes", "y", "ok", "okay", "confirm", "submit", "haan", "ha", "हाँ", "हां", "हो", "होय", "ठीक", "पुष्टि", "निश्चित"}
NO = {"no", "n", "edit", "change", "nahi", "नहीं", "नाही", "बदल"}
URGENCY = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
# replies to "which village or ward?" that are not a place name
NO_PLACE = re.compile(r"\b(cancel|skip)\b|(don'?t|do not) know|not sure|no idea|माहीत नाही|नाही माहीत|माहित नाही|पता नहीं|मालूम नहीं|रद्द", re.I)
MORE_DETAIL = re.compile(r"\b(since|not|broken|working|leaking|yesterday|today|days?|weeks?)\b|पासून|नहीं|नाही|खराब|बंद|तुटल|टूट", re.I)
EXTRA = {
    "ask_locality": {
        "en": "Which village, ward or landmark is it? Type just the name, or fill it in on the draft.",
        "hi": "यह किस गाँव, वार्ड या पहचान की जगह के पास है? केवल नाम लिखें, या ड्राफ़्ट में भरें।",
        "mr": "हे कोणत्या गावात, वॉर्डात किंवा खुणेजवळ आहे? फक्त नाव लिहा, किंवा मसुद्यात भरा.",
    },
    "danger_now": {
        "en": "If anyone is in danger right now, call 112. If you are thinking of harming yourself, you can also call Tele-MANAS on 14416. Nothing is filed until you press Confirm.",
        "hi": "यदि अभी किसी को खतरा है, तो 112 पर कॉल करें। यदि आपके मन में खुद को नुकसान पहुँचाने के विचार हैं, तो Tele-MANAS 14416 पर भी कॉल कर सकते हैं। Confirm दबाने तक शिकायत दर्ज नहीं होती।",
        "mr": "आत्ता कोणाला धोका असल्यास 112 वर कॉल करा. स्वतःला इजा करण्याचे विचार येत असल्यास Tele-MANAS 14416 वरही कॉल करू शकता. Confirm दाबेपर्यंत तक्रार नोंदवली जात नाही.",
    },
}


def new_session(lang: str = "en") -> ChatSession:
    s = ChatSession.objects.create(language=lang)
    s.messages = [{"role": "bot", "text": messages.chat("greeting", lang)}]
    s.save()
    return s


def draft_view(draft: dict, lang: str = "en", *, staff: bool = False) -> dict:
    """The structured draft the citizen checks before submitting. The AI's own confidence and model name are for staff only."""
    cat = Category.objects.select_related("department").filter(category_id=draft.get("category_id")).first()
    indicators = draft.get("sensitive_indicators") or []
    keys = ("language", "category_id", "description", "taluka", "locality", "urgency", "people_affected", "missing_details", "summary")
    out = {
        **{k: draft.get(k) for k in keys},
        "category_label": i18n.category_label(cat, lang) if cat else None,
        "department": i18n.department_name(cat.department, lang) if cat else None,
        "sla_days": cat.sla_days if cat else None,
        "sensitive_hint": bool(cat and cat.sensitive) or bool(indicators),
    }
    if staff:
        out.update({k: draft.get(k) for k in ("confidence", "sentiment", "method", "model")}, alternatives=draft.get("alternatives") or [])
    return out


def tracking_view(g: Grievance, lang: str | None = None) -> dict:
    """What the citizen sees about their own complaint: status, who has it, when, the story so far, photos and what they can do.
    Deliberately leaves out the AI's scoring (confidence, priority, policy rule, similar cases) and the notification log."""
    lang = i18n.normalise(lang or g.language)
    dept = i18n.department_name(g.department, lang)
    timeline = []
    for e in g.events.all():
        text = tl.line(e, lang, staff=False, department=dept)
        if text and e.kind in tl.CITIZEN_KINDS:
            timeline.append({"time": e.timestamp.isoformat(), "kind": e.kind, "message": text, "to_status": e.to_status})
    field_prompts = {}
    if g.category_id and (g.missing_details or g.invalid_fields):
        try:
            snap = policy_updates.active_snapshot()
            pcat = snap.categories.filter(category_id=g.category_id).first()
            if pcat:
                fdefs = {f.field_id: {"field_id": f.field_id, "prompt": f.prompt, "type": f.field_type, "constraint": f.constraint}
                         for f in snap.fields.all()}
                needed = list(dict.fromkeys(list(g.missing_details or []) + list((g.invalid_fields or {}).keys())))
                field_prompts = {fid: fdefs[fid] for fid in needed if fid in fdefs}
        except Exception:
            field_prompts = {}
    return {
        "reference_no": g.reference_no,
        "status": g.status,
        "status_label": messages.status_label(g.status, lang),
        "summary": g.summary or g.description[:140],
        "department": dept or None,
        "category": i18n.category_label(g.category, lang) or None,
        "due_at": g.due_at.isoformat() if g.due_at else None,
        "due_text": actions.due_text(g),
        "late": g.sla_state == "breached",
        "person_reviewing": g.status == Status.UNDER_HUMAN_REVIEW,
        "sensitive": g.sensitive,  # only to explain "your identity is hidden from the officers"
        "can_confirm": g.status == Status.RESOLVED_PENDING,
        "can_add_photo": (not g.identity_hiding) and g.status != Status.CLOSED,
        "photos": [photos.view(a, staff=False) for a in g.attachments.all()],
        "can_give_feedback": g.status == Status.CLOSED and g.feedback_rating is None,
        "feedback": {"rating": g.feedback_rating, "comment": g.feedback_comment} if g.feedback_rating else None,
        "rules_version": g.policy_version,
        "answers": g.answers or {},
        "missing_fields": list(g.missing_details or []),
        "invalid_fields": g.invalid_fields or {},
        "field_prompts": field_prompts,
        "evidence_mode": g.evidence_mode,
        "escalation_level": g.escalation_level,
        "escalation_due_at": g.escalation_due_at.isoformat() if g.escalation_due_at else None,
        "needs_human_intervention": g.needs_human_intervention,
        "reminder_count": g.reminder_count,
        "silent_flagged": g.silent_flagged,
        "timeline": timeline,
    }


def _bot(session: ChatSession, text: str) -> str:
    session.messages.append({"role": "bot", "text": text})
    return text


def handle_message(session: ChatSession, text: str, lang_hint: str | None = None) -> dict:
    text = (text or "").strip()
    out: list[str] = []
    session.messages.append({"role": "user", "text": text})
    lang = lang_hint if lang_hint in messages.LANGS else None

    ref = REF_RE.search(text)
    if ref:
        g = Grievance.objects.select_related("department", "category").filter(reference_no=ref.group(0).upper()).first()
        lang = lang or detect_language(text)
        if g:
            view = tracking_view(g, g.language)
            out.append(_bot(session, messages.chat("track", g.language, ref=g.reference_no, status=view["status_label"],
                                                   dept=view["department"] or "-", due=view["due_text"])))
            session.save()
            return {"session_id": str(session.session_id), "state": session.state, "language": g.language, "messages": out, "tracking": view}
        out.append(_bot(session, messages.chat("not_found", lang, ref=ref.group(0).upper())))
        session.save()
        return {"session_id": str(session.session_id), "state": session.state, "language": lang, "messages": out}

    if session.state == "awaiting_confirm" and text.lower() in YES:
        # A typed or spoken "yes" carries no account, consent or location, so it never files: show the draft and its Confirm button again.
        out.append(_bot(session, messages.chat("draft_ready", session.language)))
        session.save()
        return {"session_id": str(session.session_id), "state": session.state, "language": session.language, "messages": out,
                "draft": draft_view(session.draft, session.language)}
    if session.state == "awaiting_confirm" and text.lower() in NO:
        session.state = "collecting"
        out.append(_bot(session, messages.chat("edit_again", session.language)))
        session.save()
        return {"session_id": str(session.session_id), "state": session.state, "language": session.language, "messages": out}
    if session.state == "submitted":  # a new complaint starts a fresh collection
        session.state, session.collected_text, session.asked, session.draft, session.grievance = "collecting", "", 0, {}, None

    previous = session.draft or {}
    # a short reply to "which village or ward?" fills that field instead of being analysed as a new complaint
    if (session.state == "awaiting_confirm" and previous.get("asked_locality") and not previous.get("locality")
            and (NO_PLACE.search(text) or (len(text.split()) <= 5 and not MORE_DETAIL.search(text) and not detect_sensitive_indicators(text)))):
        if not NO_PLACE.search(text):
            session.draft = {**previous, "locality": text[:80], "missing_details": [m for m in previous.get("missing_details", []) if m != "locality"]}
        out.append(_bot(session, messages.chat("draft_ready", session.language)))
        session.save()
        return {"session_id": str(session.session_id), "state": session.state, "language": session.language, "messages": out,
                "draft": draft_view(session.draft, session.language)}

    session.collected_text = f"{session.collected_text}\n{text}".strip()
    lang = lang or detect_language(session.collected_text)
    session.language = lang

    # immediate danger: say so at once, without waiting for the draft to be confirmed
    danger = sorted(set(detect_sensitive_indicators(text)) & intake.CRITICAL_INDICATORS)
    if danger:
        out.append(_bot(session, messages.t(EXTRA, "danger_now", lang)))
        actions.audit(action="danger_notice_shown", target=str(session.session_id), agent="SafetyGate",
                      reasoning="Emergency numbers shown before confirmation", payload={"indicators": danger})

    tr = Tracer("intake_conversation", session_id=str(session.session_id), input={"text": session.collected_text, "language": lang})
    draft = intake.analyze(session.collected_text, lang, tracer=tr)
    d = draft.as_dict()
    d["language"] = lang if draft.method == "rules" else d["language"]
    if previous.get("locality") and not d.get("locality"):
        d["locality"] = previous["locality"]

    if "description" in draft.missing_details and session.asked < 2:
        session.asked += 1
        out.append(_bot(session, messages.chat("ask_more", lang)))
        session.state = "collecting"
    elif "taluka" in draft.missing_details and session.asked < 2:
        session.asked += 1
        out.append(_bot(session, messages.chat("ask_taluka", lang)))
        session.state = "collecting"
    else:
        session.draft = d
        session.state = "awaiting_confirm"
        out.append(_bot(session, messages.chat("draft_ready", lang)))
        view = draft_view(d, lang)
        if view["sensitive_hint"]:
            out.append(_bot(session, messages.chat("sensitive_notice", lang)))
        if d.get("taluka") and not d.get("locality") and not previous.get("asked_locality"):
            d["asked_locality"] = True
            session.draft = d
            out.append(_bot(session, messages.t(EXTRA, "ask_locality", lang)))
    tr.protect = draft_view(d, lang)["sensitive_hint"]
    tr.finish(output={"state": session.state, "category_id": draft.category_id, "confidence": draft.confidence})
    session.save()
    return {
        "session_id": str(session.session_id), "state": session.state, "language": lang, "messages": out,
        "draft": draft_view(session.draft, lang) if session.state == "awaiting_confirm" else None,
    }


def confirm(session: ChatSession, edits: dict, contact: dict, citizen=None, geo: dict | None = None) -> dict:
    if session.state == "submitted" and session.grievance_id:
        return _already_filed(session)
    if not session.draft:
        raise ValueError("There is no draft to confirm yet. Describe the problem first.")
    draft = dict(session.draft)
    original_category = draft.get("category_id")
    if edits.get("category_id"):
        if not Category.objects.filter(category_id=edits["category_id"]).exists():
            raise ValueError("Unknown category.")
        draft["category_id"] = edits["category_id"]
    if "taluka" in edits:
        if edits["taluka"] and edits["taluka"] not in places.talukas():
            raise ValueError("Unknown taluka.")
        draft["taluka"] = edits["taluka"] or None
    if "locality" in edits:
        draft["locality"] = (edits["locality"] or "").strip()[:80] or None
    if edits.get("urgency"):
        if edits["urgency"] not in URGENCY:
            raise ValueError("Unknown urgency.")
        draft["urgency"] = edits["urgency"]
    if edits.get("description"):
        draft["description"] = edits["description"].strip()[:1200]
        # the safety scan must also see what the citizen added while editing; signals are only ever added, never removed
        found = set(draft.get("sensitive_indicators") or []) | set(detect_sensitive_indicators(draft["description"]))
        draft["sensitive_indicators"] = sorted(found)
        if found & intake.CRITICAL_INDICATORS:
            draft["urgency"] = "CRITICAL"
    if len((draft.get("description") or "").strip()) < 10:
        raise ValueError("The description is too short.")
    corrected = draft.get("category_id") != original_category
    # a citizen may correct the category, but that alone never lifts the protection of a sensitive one: a person decides
    if corrected and Category.objects.filter(category_id=original_category, sensitive=True).exists():
        draft["sensitive_indicators"] = sorted(set(draft.get("sensitive_indicators") or []) | {"model_flagged_sensitive"})
    # claim the draft in one atomic update, so a double click or a parallel retry cannot file it twice
    mine = ChatSession.objects.filter(pk=session.pk)
    if not mine.exclude(state__in=["filing", "submitted"]).update(state="filing"):
        session.refresh_from_db()
        if session.state == "submitted" and session.grievance_id:
            return _already_filed(session)
        raise ValueError("This complaint is already being filed. Please wait a moment.")
    try:
        g = orchestrator.create_grievance(
            draft, contact=contact, channel="web_chat", citizen_corrected=corrected,
            original_text=session.collected_text, conversation_trace_id=str(session.session_id), citizen=citizen, session_id=str(session.session_id), geo=geo)
    except BaseException:
        mine.update(state=session.state)  # nothing was confirmed to the citizen: let them try again
        raise
    session.state, session.grievance = "submitted", g
    mine.update(state="submitted", grievance=g)
    lang = g.language
    out = [_bot(session, messages.chat("submitted", lang, ref=g.reference_no))]
    if g.requires_human_review:
        out.append(_bot(session, messages.chat("status_human", lang, due=actions.due_text(g))))
    else:
        out.append(_bot(session, messages.chat("status_auto", lang, dept=i18n.department_name(g.department, lang), due=actions.due_text(g))))
    session.save()
    return {"session_id": str(session.session_id), "state": "submitted", "language": lang, "messages": out, "tracking": tracking_view(g)}


def _already_filed(session: ChatSession) -> dict:
    g = session.grievance
    return {"session_id": str(session.session_id), "state": "submitted", "language": g.language, "messages": [], "tracking": tracking_view(g)}


def citizen_confirm_resolution(g: Grievance) -> Grievance:
    """The citizen confirms a resolution -> CLOSED (actor CITIZEN, never the AI)."""
    if g.status != Status.RESOLVED_PENDING:
        raise PolicyViolation("Only a resolved case waiting for confirmation can be confirmed.")
    actions.set_status(g, Status.CLOSED, actor="CITIZEN", message="Citizen confirmed the resolution")
    actions.audit(action="citizen_confirmed_resolution", target=g.reference_no, actor="CITIZEN", reasoning="Citizen confirmed the resolution")
    actions.notify(g, "closed")
    return g


def citizen_dispute_resolution(g: Grievance, reason: str = "", *, occurred_at=None, trigger_id: str | None = None) -> Grievance:
    """The citizen says the resolution is wrong -> reopen the SAME grievance and escalate one level (E7)."""
    if g.status != Status.RESOLVED_PENDING:
        raise PolicyViolation("Only a resolved case waiting for confirmation can be disputed.")
    reason = (reason or "").strip()[:500]
    actions.add_event(g, "CITIZEN", "dispute", reason or "No reason given")
    actions.audit(action="citizen_disputed_resolution", target=g.reference_no, actor="CITIZEN", reasoning=reason or "Citizen disputed the resolution")
    escalation.escalate_on_dispute(g, reason=reason or "Citizen disputed the resolution", occurred_at=occurred_at, trigger_id=trigger_id)
    actions.notify(g, "reopened")
    return g
