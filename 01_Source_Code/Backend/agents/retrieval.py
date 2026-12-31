"""Case memory (RAG): top-k semantic retrieval over the Mock Grievance History.

Retrieved cases are *supporting evidence only* – the policy gate never lets a retrieved case override the
Category Master. Vectors are held in a NumPy matrix (800 rows is tiny); on Neon the same vectors can be moved
to a pgvector column, see docs/DEPLOYMENT.md.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import requests

from django.db.models import Max

from core.models import HistoricalCase

from .embeddings import LocalHashEmbedder, cached_embed, get_embedder
from .tracing import redact

log = logging.getLogger(__name__)

STRENGTH_THRESHOLDS = {
    "local": {"strong": 0.48, "moderate": 0.30},
    "remote": {"strong": 0.78, "moderate": 0.60},
}


@dataclass
class _Index:
    model: str
    ids: list[str]
    matrix: np.ndarray
    key: tuple


_CACHE: dict[str, _Index] = {}
_FALLBACK: dict[tuple, _Index] = {}


def _load_index(model: str) -> _Index | None:
    qs = HistoricalCase.objects.filter(embedding_model=model).exclude(embedding=None)
    stats = qs.aggregate(max_id=Max("grievance_id"))
    rows = list(qs.values_list("grievance_id", "embedding"))
    if not rows:
        return None
    key = (model, len(rows), stats.get("max_id"))
    cached = _CACHE.get(model)
    if cached and cached.key == key:
        return cached
    ids = [r[0] for r in rows]
    matrix = np.asarray([r[1] for r in rows], dtype=np.float32)
    idx = _Index(model, ids, matrix, key)
    _CACHE[model] = idx
    return idx


def clear_cache() -> None:
    _CACHE.clear()
    _FALLBACK.clear()


def _local_fallback_index(emb: LocalHashEmbedder) -> _Index:
    """In-memory local index for when the remote embedder is down. Stored vectors are left untouched."""
    key = (emb.name, HistoricalCase.objects.count())
    if key not in _FALLBACK:
        rows = list(HistoricalCase.objects.values_list("grievance_id", "complaint_text"))
        matrix = np.asarray(emb.embed_many([t for _, t in rows]), dtype=np.float32)
        _FALLBACK[key] = _Index(emb.name, [i for i, _ in rows], matrix, key)
    return _FALLBACK[key]


def active_embedder_and_index():
    """Use the remote embedder only if history was embedded with it; otherwise fall back to the local one."""
    emb = get_embedder()
    idx = _load_index(emb.name)
    if idx is None and not isinstance(emb, LocalHashEmbedder):
        emb = LocalHashEmbedder()
        idx = _load_index(emb.name)
    if idx is None:  # history never embedded yet -> do it now (fast for the local embedder)
        emb = LocalHashEmbedder()
        embed_history(emb)
        idx = _load_index(emb.name)
    return emb, idx


def embed_history(embedder=None, batch: int = 200, force: bool = False) -> int:
    """Embed HistoricalCase rows, skipping rows that already have a vector for the same model unless force=True."""
    embedder = embedder or get_embedder()
    if not force:
        pks = set(HistoricalCase.objects.exclude(embedding_model=embedder.name).values_list("pk", flat=True))
        pks |= set(HistoricalCase.objects.filter(embedding_model=embedder.name, embedding=None).values_list("pk", flat=True))
        targets = list(HistoricalCase.objects.filter(pk__in=pks))
    else:
        targets = list(HistoricalCase.objects.all())
    if not targets:
        return 0
    for i in range(0, len(targets), batch):
        chunk = targets[i:i + batch]
        vecs = embedder.embed_many([c.complaint_text for c in chunk])
        for case, vec in zip(chunk, vecs, strict=False):
            case.embedding = vec
            case.embedding_model = embedder.name
        HistoricalCase.objects.bulk_update(chunk, ["embedding", "embedding_model"], batch_size=100)
    clear_cache()
    return len(targets)


def _strength_band(similarity: float, model_name: str) -> str:
    bands = STRENGTH_THRESHOLDS["local" if model_name.startswith("local-hash") else "remote"]
    if similarity >= bands["strong"]:
        return "strong"
    if similarity >= bands["moderate"]:
        return "moderate"
    return "weak"


def explain_relevance(case: HistoricalCase, similarity: float, model_name: str, *,
                      query_category_id: str | None = None, query_taluka: str | None = None) -> tuple[str, list[str]]:
    """Build an explainable, evidence-only rationale and list of limitations for why a historical case was retrieved."""
    strength = _strength_band(similarity, model_name)
    reasons: list[str] = [f"{strength.capitalize()} semantic similarity ({similarity:.2f}) via {model_name}"]
    limitations: list[str] = []

    if query_category_id:
        if case.category_id == query_category_id:
            reasons.append(f"same category ({case.category_id})")
        else:
            limitations.append(f"different category ({case.category_id} vs {query_category_id})")
    if query_taluka:
        if (case.taluka or "").lower() == query_taluka.lower():
            reasons.append(f"same taluka ({case.taluka})")
        else:
            limitations.append(f"different taluka ({case.taluka or 'unspecified'} vs {query_taluka})")
    if case.days_to_resolve is not None:
        reasons.append(f"resolved in {case.days_to_resolve}d (SLA {case.sla_days}d) by {case.resolution_actor or 'recorded actor'}")
    else:
        limitations.append("case is unfinished/pending — no final resolution outcome yet")
    if strength == "weak":
        limitations.append("weak match — treat as low-confidence context only")
    if case.sensitive or case.identity_hiding:
        limitations.append("sensitive/protected historical record — human review rules still govern")
    if case.ai_auto_closed:
        limitations.append("historical record was AI auto-closed in legacy demo data; live AI never closes cases")
    rationale = "; ".join(reasons) + ". Supporting evidence only — does not decide routing or closure."
    return rationale, limitations


def _case_dict(case: HistoricalCase, similarity: float, model_name: str = "local-hash-1024", *,
               query_category_id: str | None = None, query_taluka: str | None = None,
               redact_pii: bool = False) -> dict:
    strength = _strength_band(similarity, model_name)
    rationale, limitations = explain_relevance(
        case, float(similarity), model_name,
        query_category_id=query_category_id, query_taluka=query_taluka,
    )
    text = case.complaint_text
    res_text = case.resolution_text
    locality = case.locality
    if redact_pii:
        text = redact(text)
        res_text = redact(res_text)
        if case.identity_hiding:
            locality = ""
            text = "[Protected historical complaint summary withheld]"
    return {
        "case_id": case.grievance_id,
        "similarity": round(float(similarity), 4),
        "strength": strength,
        "category_id": case.category_id,
        "category": case.category.label,
        "taluka": case.taluka,
        "locality": locality,
        "submission_date": case.submission_date.isoformat() if case.submission_date else None,
        "resolution_date": case.resolution_date.isoformat() if case.resolution_date else None,
        "status": case.status,
        "text": text,
        "resolution_text": res_text,
        "resolution_actor": case.resolution_actor,
        "days_to_resolve": case.days_to_resolve,
        "sla_days": case.sla_days,
        "sensitive": case.sensitive,
        "identity_hiding": case.identity_hiding,
        "relevance_rationale": rationale,
        "limitations": limitations,
        "embedding_model": model_name,
    }


def search(query_text: str, k: int = 5, exclude_ids: set[str] | None = None, *,
           category_id: str | None = None, taluka: str | None = None,
           resolved_only: bool = False, redact_pii: bool = False) -> list[dict]:
    emb, idx = active_embedder_and_index()
    used_model = idx.model
    try:
        vector = cached_embed(emb, query_text)
    except (requests.RequestException, KeyError, ValueError) as exc:
        log.warning("query embedding failed (%s); searching with the local embedder", type(exc).__name__)
        emb = LocalHashEmbedder()
        idx = _local_fallback_index(emb)
        used_model = idx.model
        vector = cached_embed(emb, query_text)
    q = np.asarray(vector, dtype=np.float32)
    sims = idx.matrix @ q
    order = np.argsort(-sims)
    candidate_ids: list[tuple[str, float]] = []
    scan_limit = max(k * 6, 40) if (category_id or taluka or resolved_only) else k
    for i in order:
        cid = idx.ids[int(i)]
        if exclude_ids and cid in exclude_ids:
            continue
        candidate_ids.append((cid, float(sims[int(i)])))
        if len(candidate_ids) >= scan_limit:
            break
    qs = HistoricalCase.objects.select_related("category").filter(grievance_id__in=[p[0] for p in candidate_ids])
    if resolved_only:
        qs = qs.exclude(resolution_date=None)
    cases = {c.grievance_id: c for c in qs}
    out: list[dict] = []
    for cid, s in candidate_ids:
        case = cases.get(cid)
        if not case:
            continue
        if category_id and case.category_id != category_id:
            continue
        if taluka and (case.taluka or "").lower() != taluka.lower():
            continue
        out.append(_case_dict(
            case, s, used_model,
            query_category_id=category_id, query_taluka=taluka, redact_pii=redact_pii,
        ))
        if len(out) >= k:
            break
    return out


def category_votes(cases: list[dict]) -> dict[str, float]:
    """Similarity-weighted vote share per category among retrieved cases (sums to 1)."""
    votes: dict[str, float] = {}
    for c in cases:
        w = max(c["similarity"], 0.0) ** 2
        votes[c["category_id"]] = votes.get(c["category_id"], 0.0) + w
    total = sum(votes.values())
    return {k: v / total for k, v in votes.items()} if total else {}
