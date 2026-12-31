"""Tests for Extension E4: Field verification and anti-spoofing."""
import io

import numpy as np
import pytest
from django.contrib.auth import get_user_model
from PIL import Image, ImageDraw

from agents import images, photos
from core.models import Category
from grievances.models import Attachment, Grievance, Status

User = get_user_model()
OFFICER = {"HTTP_X_OFFICER_KEY": "demo-officer"}


def _make_textured_image(seed: int = 1, size=(240, 240)) -> bytes:
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)
    im = Image.fromarray(arr, "RGB")
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 120, 120], fill=(200, 40, 40))
    d.ellipse([100, 100, 200, 200], fill=(40, 180, 90))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _make_crop(raw: bytes) -> bytes:
    im = Image.open(io.BytesIO(raw))
    w, h = im.size
    crop = im.crop((int(w * 0.1), int(h * 0.1), int(w * 0.7), int(h * 0.7)))
    buf = io.BytesIO()
    crop.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _make_blurry_image() -> bytes:
    # Smooth gradient (sharpness low, stddev > 2 so not rejected as blank)
    arr = np.tile(np.linspace(60, 180, 200, dtype=np.uint8), (200, 1))
    im = Image.fromarray(np.stack([arr, arr, arr], axis=2), "RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


@pytest.mark.django_db
def test_e4_cropped_copy_blur_missing_timestamp_and_self_approval():
    cat = Category.objects.get(category_id="C001")
    u_uploader = User.objects.create_user(username="off_up", password="pw")
    u_reviewer = User.objects.create_user(username="off_rev", password="pw")
    g = Grievance.objects.create(
        category=cat, department=cat.department, taluka="Nanded", locality="Station Road",
        original_text="Pothole", description="Pothole", evidence_mode="before_after", status=Status.ROUTED,
    )

    before_raw = _make_textured_image(seed=10)
    photos.add_photo(g, kind=Attachment.BEFORE, raw=before_raw, user=u_uploader, role="CITIZEN")

    # Cropped copy of BEFORE submitted as AFTER
    crop_raw = _make_crop(before_raw)
    att_crop = photos.add_photo(g, kind=Attachment.AFTER, raw=crop_raw, user=u_uploader, role="HUMAN_OFFICER")
    prov = att_crop.provenance
    assert any(s["code"] == "missing_timestamp" for s in prov["signals"])
    assert any(s["code"] == "cropped_copy" for s in prov["signals"])
    assert prov["needs_human_review"] is True
    assert len(prov["suspicious"]) >= 1
    assert len(prov["uncertain"]) >= 1
    assert att_crop.verification["closes_nothing"] is True

    # Blurry image -> uncertain, asks for clearer photo (does NOT claim fraud)
    att_blur = photos.add_photo(g, kind=Attachment.AFTER, raw=_make_blurry_image(), user=u_uploader, role="HUMAN_OFFICER")
    assert any(s["code"] == "blurry_image" for s in att_blur.provenance["signals"])
    assert att_blur.provenance["needs_human_review"] is True

    # Uploader CANNOT approve their own doubtful evidence
    with pytest.raises(PermissionError):
        photos.review_evidence(att_crop, decision="APPROVED", note="Looks fine to me", reviewer=u_uploader, reviewer_name="off_up")

    # Independent reviewer CAN record verdict
    photos.review_evidence(att_crop, decision="NEEDS_MORE_EVIDENCE", note="Appears cropped from before photo; retake wide shot.", reviewer=u_reviewer, reviewer_name="off_rev")
    att_crop.refresh_from_db()
    assert att_crop.review_verdict == "NEEDS_MORE_EVIDENCE"

    # Evidence mode 'before_after' blocks resolution while doubtful photo is unapproved
    ok, msg = photos.check_evidence_requirement(g)
    assert ok is False
    assert "human reviewer" in msg.lower()


def test_e4_crop_detector_unit():
    src = _make_textured_image(seed=7, size=(280, 280))
    crop = _make_crop(src)
    other = _make_textured_image(seed=99, size=(280, 280))
    assert images.detect_crop_match(src, crop)["is_crop"] is True
    assert images.detect_crop_match(src, other)["is_crop"] is False
