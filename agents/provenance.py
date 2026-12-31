"""Where did this photo come from? Signals for the officer, never a verdict.

Nothing here can prove a picture is real or fake: metadata can be removed, positions can be faked, and an honest photo can
come from a gallery or a chat app. The aim is narrower: tie every photo to a confirmed account, and put the facts an officer
would want in front of them (device position, camera details, reuse on other complaints, AI-tool markers) next to the photo.
Citizens never see any of it.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from django.utils import timezone

from core import geo
from grievances.models import Attachment, Grievance

from . import images, media

NEAR_DUPLICATE_BITS = 6  # perceptual-hash distance (of 64) at or below which two photos are treated as candidate reuse
BLUR_SHARPNESS_MIN = 25.0  # edge variance below this flags an unclear/blurry image (asks for clearer evidence)
FAR_FROM_PLACE_KM = 45  # a position this far from the complaint's taluka headquarters is flagged (talukas are ~30-60 km across)
GPS_MISMATCH_KM = 3
OLD_PHOTO_DAYS = 7
LEVELS = {"ok": 0, "info": 1, "warn": 2, "alert": 3}


def clean_device(raw) -> dict | None:
    """Position sent by the browser: {lat, lng, accuracy}. Anything malformed counts as 'not shared'."""
    if not isinstance(raw, dict) and not hasattr(raw, "get"):
        return None
    lat, lng = raw.get("lat"), raw.get("lng")
    if lat in (None, "") or lng in (None, "") or not geo.valid_position(lat, lng):
        return None
    try:
        acc = float(raw.get("accuracy")) if raw.get("accuracy") not in (None, "") else None
    except (TypeError, ValueError):
        acc = None
    return {"lat": round(float(lat), 5), "lng": round(float(lng), 5), "accuracy_m": round(acc) if acc is not None and 0 <= acc < 100000 else None}


def _parse_exif_time(text: str):
    try:
        return datetime.strptime(text, "%Y:%m:%d %H:%M:%S").replace(tzinfo=timezone.get_current_timezone())
    except (TypeError, ValueError):
        return None


def assess(g: Grievance, proc, device: dict | None, user=None, kind: str = Attachment.BEFORE) -> dict:
    meta = proc.meta or {}
    sig: list[dict] = []

    def add(code: str, level: str, **params):
        sig.append({"code": code, "level": level, "params": params})

    if meta.get("ai_markers"):
        add("ai_marker", "alert", markers=meta["ai_markers"])
    if meta.get("content_credentials"):
        add("content_credentials", "info")
    if not meta.get("camera"):
        add("no_camera_data", "info")
    if meta.get("software") and not meta.get("ai_markers"):
        add("edited_software", "info", software=meta["software"])

    # the same picture on other complaints
    same = Attachment.objects.filter(sha256=proc.sha256).exclude(grievance=g).select_related("grievance")[:5]
    own_id = getattr(user, "pk", None)
    for a in same:
        add("reused_same_account" if (own_id and a.uploaded_by_id == own_id) else "reused_other_account",
            "info" if (own_id and a.uploaded_by_id == own_id) else "alert", reference=a.grievance.reference_no)
    seen = {s["params"].get("reference") for s in sig if s["code"].startswith("reused")}
    if proc.dhash:
        rows = (Attachment.objects.exclude(grievance=g).exclude(dhash="").exclude(sha256=proc.sha256)
                .values_list("dhash", "grievance__reference_no", "uploaded_by_id").order_by("-id")[:3000])
        for dh, ref, uid in rows:
            if ref in seen or geo_bits(dh, proc.dhash) > NEAR_DUPLICATE_BITS:
                continue
            own = bool(own_id and uid == own_id)
            add("similar_same_account" if own else "similar_other_account", "info" if own else "warn", reference=ref)
            seen.add(ref)
            if len(seen) >= 6:
                break

    # position: where the phone was, against where the complaint says the problem is
    place = geo.position(g.taluka)
    if device is None:
        add("location_not_shared", "warn")
    else:
        if place:
            km = geo.distance_km((device["lat"], device["lng"]), place)
            if km > FAR_FROM_PLACE_KM:
                add("device_far_from_place", "warn", km=round(km), taluka=g.taluka)
        elif geo.distance_km((device["lat"], device["lng"]), geo.CENTRE) > geo.DISTRICT_RADIUS_KM:
            add("device_outside_district", "warn")
    if meta.get("gps"):
        ref_point = (device["lat"], device["lng"]) if device else place
        if ref_point:
            km = geo.distance_km(tuple(meta["gps"]), ref_point)
            if km > (GPS_MISMATCH_KM if device else FAR_FROM_PLACE_KM):
                add("photo_gps_mismatch", "warn", km=round(km, 1))
            else:
                add("photo_gps_matches", "ok")
    taken = _parse_exif_time(meta.get("taken_at", ""))
    if not taken:
        # Missing timestamp is a reason to request additional evidence — NOT proof of cheating.
        add("missing_timestamp", "info")
    elif timezone.now() - taken > timedelta(days=OLD_PHOTO_DAYS):
        add("taken_long_before", "warn", days=(timezone.now() - taken).days)

    sharpness = meta.get("sharpness")
    if sharpness is not None and sharpness < BLUR_SHARPNESS_MIN:
        add("blurry_image", "warn", sharpness=round(float(sharpness), 1))

    # Compare against BEFORE photos on the SAME grievance for cropped copies & reversed capture order
    if kind == Attachment.AFTER:
        before_rows = list(g.attachments.filter(kind=Attachment.BEFORE).order_by("created_at"))
        for b in before_rows:
            if b.sha256 == proc.sha256:
                add("reused_before_photo", "alert", reference=g.reference_no)
            else:
                b_bytes = media.read_bytes(b)
                if b_bytes:
                    crop = images.detect_crop_match(b_bytes, proc.jpeg)
                    if crop["is_crop"]:
                        add("cropped_copy", "alert", score=crop["score"])
            b_taken = _parse_exif_time((b.provenance or {}).get("taken_at", ""))
            if taken and b_taken and taken < b_taken:
                add("capture_order_reversed", "alert")

    matched: list[str] = []
    suspicious: list[str] = []
    uncertain: list[str] = []
    next_evidence: list[str] = []

    for s in sig:
        c = s["code"]
        if c == "photo_gps_matches":
            matched.append("Photo GPS matches the reported area.")
        elif c in {"ai_marker", "reused_other_account", "reused_before_photo", "cropped_copy", "capture_order_reversed"}:
            suspicious.append(f"Signal {c}: requires independent human review.")
        elif c in {"similar_other_account", "device_far_from_place", "device_outside_district", "photo_gps_mismatch", "taken_long_before"}:
            suspicious.append(f"Signal {c}: mismatch or possible reuse detected.")
        elif c in {"missing_timestamp", "location_not_shared", "no_camera_data"}:
            uncertain.append(f"Signal {c}: missing metadata is inconclusive (does not prove cheating).")
            if c == "missing_timestamp":
                next_evidence.append("Request a timestamped follow-up photo or supervisor site note.")
            elif c == "location_not_shared":
                next_evidence.append("Request location confirmation or landmark reference.")
        elif c == "blurry_image":
            uncertain.append("Photo appears blurry or unclear (request clearer evidence; does not prove cheating).")
            next_evidence.append("Request a sharper, well-lit comparison photo.")

    if not suspicious and not uncertain and device is not None:
        matched.append("Device location shared within the expected district/taluka.")
    if taken and not any(s["code"] in {"taken_long_before", "capture_order_reversed"} for s in sig):
        matched.append(f"Capture timestamp present ({meta.get('taken_at')}).")

    needs_review = bool(suspicious or uncertain)
    if suspicious and not next_evidence:
        next_evidence.append("Assign an independent reviewer to inspect original photos and site logs.")

    top = max((LEVELS[s["level"]] for s in sig), default=0)
    return {
        "level": {0: "ok", 1: "info", 2: "warn", 3: "alert"}[top],
        "signals": sig,
        "device": device,
        "camera": meta.get("camera", ""),
        "taken_at": meta.get("taken_at", ""),
        "exif_gps": meta.get("gps"),
        "sharpness": sharpness,
        "matched": matched,
        "suspicious": suspicious,
        "uncertain": uncertain,
        "next_evidence_request": next_evidence,
        "needs_human_review": needs_review,
        "checked_at": timezone.now().isoformat(),
        "note": "Signals only. They cannot prove that a photo is genuine or fake; an AI assessment alone cannot prove a repair happened.",
    }


def geo_bits(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")
