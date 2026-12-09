"""Feature 035 -- T073: TEMPLATE-FURNITURE natural-key measures (CmDomainQ, CmPerson).

Source of authority: specs/035-fullsweep-fidelity/reviews/cycle24-domain.md
(items 1-5), option (a): a fourth coverage-floor disposition,
``excluded_template_furniture_natural_key``.

WHY THESE TWO CLASSES ARE NOT COMPARED BY GUID
----------------------------------------------
* ``CmDomainQ`` question GUIDs are minted per project at list import: in the
  cycle-18 live pass the same 1,785 owning domains carried an identical per-domain
  question count and ordered question GUIDs that differed in ALL 1,785. Identity
  pairing can never match, so the pairing key is the OWNING DOMAIN's GUID (which
  is identical across projects) and never a question GUID.
* ``CmPerson`` is GUID-identical stock furniture (the default user), so the measure
  is set containment on GUIDs.

The engine has no create site for either class, so a divergence is not engine
loss: it is reported as ``AUTHORED_NOT_CARRIED`` (REPORT-ONLY). That lowers the
coverage block's ``reports_clean`` and NOTHING ELSE. No verdict path reads it, and
none is invented here (cycle24-domain.md item 4: wiring it into a verdict belongs
to T074 or later).

PURE. Nothing in this module imports LCM or ``coverage``; the measures take plain
dicts, so they are hermetic and run on both sides' pre-extracted data. The thin
LIVE adapter (``extract_template_inputs``) takes an already-open
``field_reader.FieldReader`` and the project's ``{class: [guid]}`` enumeration; it
is called from ``fieldplane.gather_field_plane_side`` in the SAME project open the
field plane already makes. It is wrapped so a failure becomes a recorded error and
the class then reports NOT-EVALUATED -- never NATURAL_KEY_MEASURED.

THE SUB-KINDS (all under AUTHORED_NOT_CARRIED)
----------------------------------------------
Direction is fixed: "extra" means the SOURCE has more.

* ``EXTRA_QUESTION``   -- a domain's source question count exceeds the target's, or
                          the domain exists in the source only (``domain_present_on``
                          = "source"); the question keys are recorded.
* ``MISSING_QUESTION`` -- the target has more, or the domain exists in the target
                          only (``domain_present_on`` = "target").
* ``TEXT_DIVERGENT``   -- equal counts, different multisets of question keys. Wins
                          over a coexisting reorder (item 2, classification order).
* ``ORDER_DIVERGENT``  -- equal counts, equal multisets, different sequence. Kept a
                          distinct kind and never merged into an authored-question
                          count: it is the signal #305 cares about.
* ``SOURCE_ONLY_WS``   -- the source has a writing-system alternative on a field
                          that the target's paired domain has none of. Counted per
                          (field, ws); never read as equal; not asserted to be
                          #305-class loss (there is no create site); kept OUT of
                          the text-divergence count.
* ``EXTRA_PERSON``     -- a source CmPerson GUID absent from the target.
* ``PERSON_NAME_CHANGED`` -- a shared GUID whose Name differs on a shared ws (or
                          that has no shared ws at all, which cannot be shown equal).
* ``PERSON_MISSING_IN_SOURCE`` -- a STOCK target person (``STOCK_PERSON_GUIDS``)
                          absent from the source. Any other target-only person is
                          counted in ``stats`` and is NOT an item (item 5).

NORMALISATION (item 2). Compare only writing systems present on BOTH sides (per
domain and field); strip and NFC-normalise; no case folding; an empty string is
the same as an absent one. A question's key is the tuple of ``(field, ws, text)``
over the shared ws in sorted order, for each compared field in fixed order. Keys
are handled as multisets.

COMPARED FIELDS. ``CmDomainQ`` has three stored text fields, confirmed by a
read-only ``FieldReader.schema("CmDomainQ")`` on Ejagham Mini (T073, 2026-12-09):
``Question`` (MultiUnicode), ``ExampleWords`` (MultiUnicode) and
``ExampleSentences`` (MultiString). All three are multistring text, so all three
are compared (``QUESTION_FIELDS``). ``ExampleSentences`` is NOT a sequence.

KNOWN BLIND SPOTS, recorded rather than hidden
----------------------------------------------
* A target-only writing-system alternative is not reported (the ruling asks only
  for source-only). ``stats["target_only_ws_domain_fields"]`` counts them.
* When a domain-field has NO shared ws but the source has text, the text
  comparison is vacuous; the source text surfaces as SOURCE_ONLY_WS and
  ``stats["vacuous_text_domain_fields"]`` counts the domain-fields concerned.
* A domain present on one side only whose question list is empty yields no item:
  plane 1 already measures CmSemanticDomain identity.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Iterable, Mapping, Optional

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

#: The report-only status the sub-kinds sit under.
AUTHORED_NOT_CARRIED = "AUTHORED_NOT_CARRIED"

KIND_EXTRA_QUESTION = "EXTRA_QUESTION"
KIND_MISSING_QUESTION = "MISSING_QUESTION"
KIND_TEXT_DIVERGENT = "TEXT_DIVERGENT"
KIND_ORDER_DIVERGENT = "ORDER_DIVERGENT"
KIND_SOURCE_ONLY_WS = "SOURCE_ONLY_WS"
KIND_EXTRA_PERSON = "EXTRA_PERSON"
KIND_PERSON_NAME_CHANGED = "PERSON_NAME_CHANGED"
KIND_PERSON_MISSING_IN_SOURCE = "PERSON_MISSING_IN_SOURCE"

#: Every sub-kind of AUTHORED_NOT_CARRIED, in the order a report lists them.
SUB_KINDS: tuple = (
    KIND_EXTRA_QUESTION, KIND_MISSING_QUESTION, KIND_TEXT_DIVERGENT,
    KIND_ORDER_DIVERGENT, KIND_SOURCE_ONLY_WS,
    KIND_EXTRA_PERSON, KIND_PERSON_NAME_CHANGED, KIND_PERSON_MISSING_IN_SOURCE,
)

CLASS_DOMAIN_Q = "CmDomainQ"
CLASS_PERSON = "CmPerson"

MEASURE_PER_OWNER_ORDERED_NATURAL_KEY = "per_owner_ordered_natural_key"
MEASURE_GUID_SUBSET = "guid_subset"
#: Floor ``measure`` value -> the class this module implements it for.
MEASURES: Mapping = {
    MEASURE_PER_OWNER_ORDERED_NATURAL_KEY: CLASS_DOMAIN_Q,
    MEASURE_GUID_SUBSET: CLASS_PERSON,
}

#: The CmDomainQ text fields compared (confirmed read-only on Ejagham Mini).
QUESTION_FIELDS: tuple = ("Question", "ExampleWords", "ExampleSentences")

#: The one STOCK CmPerson the template ships: "Default User". Measured identical
#: in Ejagham Mini and a freshly restored Target (cycle18-verification-live.md
#: Step 2). PERSON_MISSING_IN_SOURCE is reserved for a person on this list.
STOCK_PERSON_GUIDS: frozenset = frozenset({"5d543e4f-50d7-41fe-93a7-cf851c1d229e"})

#: How many items OF EACH SUB-KIND ``TemplateResult.as_dict`` publishes. The full list stays on the
#: result object (``.items``); a side file is not written (T073 deviation, see the
#: programmer report).
DEFAULT_SAMPLE_LIMIT = 25


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------


def normalise_text(value) -> str:
    """Strip and NFC-normalise. No case folding. ``None`` and empty -> ``""``."""
    if value is None:
        return ""
    return unicodedata.normalize("NFC", str(value)).strip()


def _normalised_alts(alts) -> dict:
    """``{ws: text}`` with empty text dropped (empty == absent)."""
    out: dict = {}
    for ws, text in (alts or {}).items():
        t = normalise_text(text)
        if t:
            out[str(ws)] = t
    return out


# ---------------------------------------------------------------------------
# The result
# ---------------------------------------------------------------------------


@dataclass
class TemplateResult:
    """One class's natural-key measurement. ``items`` is the full list (every
    divergence, each a dict with ``kind``); ``as_dict`` publishes counts and a
    bounded sample."""

    class_name: str
    measure: str
    comparisons: int = 0
    items: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    sample_limit: int = DEFAULT_SAMPLE_LIMIT

    @property
    def counts_by_kind(self) -> dict:
        c = Counter(i["kind"] for i in self.items)
        return {k: c[k] for k in SUB_KINDS if c.get(k)}

    @property
    def authored_not_carried(self) -> int:
        return len(self.items)

    @property
    def source_only_ws_alternatives(self) -> dict:
        """``{ws: question alternatives}`` -- SOURCE_ONLY_WS summed per ws over
        fields and domains. Separate from every text-divergence count."""
        out: dict = {}
        for i in self.items:
            if i["kind"] == KIND_SOURCE_ONLY_WS:
                out[i["ws"]] = out.get(i["ws"], 0) + int(i.get("count", 0))
        return dict(sorted(out.items()))

    def sample(self) -> list:
        """The bounded sample, PER KIND (QC cycle 24 P2-1): up to
        ``sample_limit`` items of EACH sub-kind, in ``SUB_KINDS`` order. A flat
        first-N cut let thousands of SOURCE_ONLY_WS items bury a single
        ORDER_DIVERGENT -- the signal #305 needs -- out of the sample."""
        shown: list = []
        for kind in SUB_KINDS:
            shown.extend([i for i in self.items if i["kind"] == kind][: self.sample_limit])
        return shown

    def as_dict(self) -> dict:
        shown = self.sample()
        return {
            "class": self.class_name,
            "measure": self.measure,
            "ran": True,
            "comparisons_performed": self.comparisons,
            "authored_not_carried": self.authored_not_carried,
            "counts_by_kind": self.counts_by_kind,
            "source_only_ws_alternatives": self.source_only_ws_alternatives,
            "stats": dict(self.stats),
            "sample": [dict(i) for i in shown],
            "sample_limit": self.sample_limit,
            "sample_truncated": len(self.items) > len(shown),
        }


def _bounded(keys, limit: int = 5) -> list:
    """A short, JSON-able view of question keys for an item."""
    out = []
    for k in list(keys)[:limit]:
        out.append([list(t) for t in k])
    return out


# ---------------------------------------------------------------------------
# CmDomainQ
# ---------------------------------------------------------------------------


def _lower_keys(by_domain: Mapping, side: str) -> dict:
    """Domain GUIDs compared case-insensitively, as ``measure_persons`` does for
    person GUIDs (QC cycle 24 P3-2). Two keys that collide once lowered are a
    malformed input and RAISE rather than one silently replacing the other."""
    out: dict = {}
    for k, v in by_domain.items():
        lk = str(k).lower()
        if lk in out:
            raise ValueError("[T073] %s domain GUID %r appears twice "
                             "(case-insensitively)" % (side, lk))
        out[lk] = v
    return out


def _field_ws(questions: Iterable, fld: str) -> set:
    ws: set = set()
    for q in questions:
        ws.update(_normalised_alts((q or {}).get(fld)))
    return ws


def measure_domain_questions(
    source: Mapping,
    target: Mapping,
    *,
    fields: tuple = QUESTION_FIELDS,
    sample_limit: int = DEFAULT_SAMPLE_LIMIT,
) -> TemplateResult:
    """cycle24-domain.md item 2, exactly.

    ``source`` / ``target``: ``{domain_guid: [question, ...]}``, the list in the
    owning domain's ``Questions`` order; ``question`` = ``{field: {ws: text}}``.
    Pairing is by the owning domain GUID, NEVER by a question GUID.

    ``comparisons`` is the number of domains examined (the union of both sides).
    """
    source, target = _lower_keys(source, "source"), _lower_keys(target, "target")
    res = TemplateResult(class_name=CLASS_DOMAIN_Q,
                         measure=MEASURE_PER_OWNER_ORDERED_NATURAL_KEY,
                         sample_limit=sample_limit)
    stats = {
        "domains_source": len(source), "domains_target": len(target),
        "domains_compared": 0, "domains_clean": 0,
        "questions_source": sum(len(v) for v in source.values()),
        "questions_target": sum(len(v) for v in target.values()),
        "domains_only_in_source": 0, "domains_only_in_target": 0,
        "vacuous_text_domain_fields": 0, "target_only_ws_domain_fields": 0,
    }
    res.stats = stats
    for domain in sorted(set(source) | set(target)):
        stats["domains_compared"] += 1
        src_q = list(source.get(domain) or ())
        tgt_q = list(target.get(domain) or ())
        in_src, in_tgt = domain in source, domain in target

        if not (in_src and in_tgt):
            # One-sided domain: reported, never dropped and never read as equal.
            # No new kind: its questions are EXTRA (source only) or MISSING
            # (target only), with ``domain_present_on`` saying why.
            side = "source" if in_src else "target"
            stats["domains_only_in_" + side] += 1
            qs = src_q if in_src else tgt_q
            if qs:
                res.items.append({
                    "kind": KIND_EXTRA_QUESTION if in_src else KIND_MISSING_QUESTION,
                    "domain": domain, "domain_present_on": side,
                    "source_count": len(src_q), "target_count": len(tgt_q),
                })
            continue

        # Shared writing systems, PER FIELD and per domain (computed before any
        # pairing so every question's key is built over the same ws set).
        shared: dict = {}
        item_before = len(res.items)
        for fld in fields:
            s_ws, t_ws = _field_ws(src_q, fld), _field_ws(tgt_q, fld)
            shared[fld] = sorted(s_ws & t_ws)
            stats["target_only_ws_domain_fields"] += 1 if (t_ws - s_ws) else 0
            if (s_ws or t_ws) and not shared[fld] and s_ws:
                stats["vacuous_text_domain_fields"] += 1
            for ws in sorted(s_ws - t_ws):
                n = sum(1 for q in src_q if ws in _normalised_alts((q or {}).get(fld)))
                res.items.append({
                    "kind": KIND_SOURCE_ONLY_WS, "domain": domain,
                    "field": fld, "ws": ws, "count": n,
                })

        def key(q) -> tuple:
            return tuple(
                (fld, ws, _normalised_alts((q or {}).get(fld)).get(ws, ""))
                for fld in fields for ws in shared[fld]
            )

        s_keys = [key(q) for q in src_q]
        t_keys = [key(q) for q in tgt_q]
        base = {"domain": domain, "source_count": len(s_keys), "target_count": len(t_keys)}
        if len(s_keys) != len(t_keys):
            sc, tc = Counter(s_keys), Counter(t_keys)
            res.items.append(dict(
                base,
                kind=KIND_EXTRA_QUESTION if len(s_keys) > len(t_keys) else KIND_MISSING_QUESTION,
                source_only_keys=_bounded((sc - tc).elements()),
                target_only_keys=_bounded((tc - sc).elements()),
            ))
        elif s_keys == t_keys:
            if len(res.items) == item_before:
                stats["domains_clean"] += 1
        elif Counter(s_keys) == Counter(t_keys):
            res.items.append(dict(base, kind=KIND_ORDER_DIVERGENT))
        else:
            sc, tc = Counter(s_keys), Counter(t_keys)
            res.items.append(dict(
                base, kind=KIND_TEXT_DIVERGENT,
                source_only_keys=_bounded((sc - tc).elements()),
                target_only_keys=_bounded((tc - sc).elements()),
            ))
    res.comparisons = stats["domains_compared"]
    return res


# ---------------------------------------------------------------------------
# CmPerson
# ---------------------------------------------------------------------------


def _names_differ(src_name, tgt_name) -> bool:
    """True when the two Names are NOT shown equal: they differ on a shared ws, or
    they share no ws at all (nothing can show them equal). Both empty -> equal."""
    s, t = _normalised_alts(src_name), _normalised_alts(tgt_name)
    if not s and not t:
        return False
    shared = set(s) & set(t)
    if not shared:
        return True
    return any(s[ws] != t[ws] for ws in shared)


def measure_persons(
    source: Mapping,
    target: Mapping,
    *,
    stock_guids: frozenset = STOCK_PERSON_GUIDS,
    sample_limit: int = DEFAULT_SAMPLE_LIMIT,
) -> TemplateResult:
    """cycle24-domain.md item 5. ``source`` / ``target``: ``{person_guid:
    {"Name": {ws: text}}}``. No notebook walk.

    ``comparisons`` = source persons examined + stock target persons checked."""
    src = {str(g).lower(): v for g, v in source.items()}
    tgt = {str(g).lower(): v for g, v in target.items()}
    stock = {str(g).lower() for g in stock_guids}
    res = TemplateResult(class_name=CLASS_PERSON, measure=MEASURE_GUID_SUBSET,
                         sample_limit=sample_limit)
    for g in sorted(src):
        if g not in tgt:
            res.items.append({"kind": KIND_EXTRA_PERSON, "person": g})
        elif _names_differ((src[g] or {}).get("Name"), (tgt[g] or {}).get("Name")):
            res.items.append({"kind": KIND_PERSON_NAME_CHANGED, "person": g})
    for g in sorted(stock & set(tgt) - set(src)):
        res.items.append({"kind": KIND_PERSON_MISSING_IN_SOURCE, "person": g})
    res.comparisons = len(src) + len(stock & set(tgt))
    res.stats = {
        "persons_source": len(src), "persons_target": len(tgt),
        # Information only (item 5): a non-stock target person absent from the
        # source is not an item.
        "target_only_not_stock": len(set(tgt) - set(src) - stock),
    }
    return res


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def measure_class(class_name: str, source_inputs, target_inputs, *,
                  sample_limit: int = DEFAULT_SAMPLE_LIMIT) -> TemplateResult:
    """Run the one measure a class is on the floor for."""
    if class_name == CLASS_DOMAIN_Q:
        return measure_domain_questions(source_inputs, target_inputs,
                                        sample_limit=sample_limit)
    if class_name == CLASS_PERSON:
        return measure_persons(source_inputs, target_inputs, sample_limit=sample_limit)
    raise ValueError("no template-furniture measure is implemented for %r" % (class_name,))


def measure_template_classes(floor_classes: Iterable[str], source_side, target_side, *,
                             sample_limit: int = DEFAULT_SAMPLE_LIMIT) -> dict:
    """``{class: TemplateResult | None}`` for every class on the floor's template
    list, from the two sides' ``template_furniture`` attribute
    (``{class: inputs | {"error": text}}``).

    A class whose input is missing, errored, or whose measure raised maps to
    ``{"ran": False, "error": text}`` -- NEVER a result, so it can only read
    NOT-EVALUATED downstream. Neither side being supplied at all is the same."""
    out: dict = {}
    src_all = getattr(source_side, "template_furniture", None)
    tgt_all = getattr(target_side, "template_furniture", None)
    for cls in floor_classes:
        err = None
        if src_all is None or tgt_all is None:
            err = "the side's template_furniture inputs were not gathered"
        else:
            s_in, t_in = src_all.get(cls), tgt_all.get(cls)
            for label, v in (("source", s_in), ("target", t_in)):
                if v is None:
                    err = "no %s input for %s" % (label, cls)
                elif isinstance(v, Mapping) and "__error__" in v:
                    err = "%s read failed: %s" % (label, v["__error__"])
        if err is None:
            try:
                out[cls] = measure_class(cls, s_in, t_in, sample_limit=sample_limit)
                continue
            except Exception as exc:  # noqa: BLE001 -- recorded, never a result
                err = "%s: %s" % (type(exc).__name__, str(exc)[:300])
        out[cls] = {"ran": False, "error": err}
    return out


# ---------------------------------------------------------------------------
# Live extraction adapter (read-only; takes an already-open FieldReader)
# ---------------------------------------------------------------------------


def extract_domain_questions(reader, objects_by_class: Mapping) -> tuple:
    """``({domain_guid: [question, ...]}, stats)`` from an open ``FieldReader``.

    Questions are taken in each owning CmSemanticDomain's ``Questions`` sequence
    order (so ordinal position is the sequence index, never the ``OwnOrd``
    bookkeeping value). ``stats["questions_unreached"]`` counts CmDomainQ objects
    the enumeration holds that no domain's sequence reached; it is published, never
    zeroed."""
    out: dict = {}
    reached = 0
    for dom in objects_by_class.get("CmSemanticDomain") or ():
        qs = reader.read_fields("CmSemanticDomain", dom, ("Questions",)).get("Questions") or []
        row = []
        for qg in qs:
            vals = reader.read_fields(CLASS_DOMAIN_Q, qg, QUESTION_FIELDS)
            row.append({f: dict(vals.get(f) or {}) for f in QUESTION_FIELDS})
        # EVERY domain is keyed, even one with no questions: a domain that is
        # present with zero questions is not a domain that is absent.
        out[str(dom).lower()] = row
        reached += len(row)
    total = len(objects_by_class.get(CLASS_DOMAIN_Q) or ())
    return out, {"questions_enumerated": total, "questions_reached": reached,
                 "questions_unreached": total - reached}


def extract_persons(reader, objects_by_class: Mapping) -> dict:
    """``{person_guid: {"Name": {ws: text}}}``."""
    out: dict = {}
    for g in objects_by_class.get(CLASS_PERSON) or ():
        vals = reader.read_fields(CLASS_PERSON, g, ("Name",))
        out[str(g).lower()] = {"Name": dict(vals.get("Name") or {})}
    return out


def extract_template_inputs(reader, objects_by_class: Mapping,
                            classes: Iterable[str] = (CLASS_DOMAIN_Q, CLASS_PERSON)) -> tuple:
    """``({class: inputs | {"__error__": text}}, {class: stats})``.

    One failure costs that class's measurement, not the gather: the error is
    recorded verbatim and ``measure_template_classes`` then reports the class
    NOT-EVALUATED."""
    inputs: dict = {}
    stats: dict = {}
    for cls in classes:
        try:
            if cls == CLASS_DOMAIN_Q:
                inputs[cls], stats[cls] = extract_domain_questions(reader, objects_by_class)
            elif cls == CLASS_PERSON:
                inputs[cls] = extract_persons(reader, objects_by_class)
                stats[cls] = {"persons_enumerated": len(objects_by_class.get(CLASS_PERSON) or ())}
            else:
                inputs[cls] = {"__error__": "no extractor for %r" % (cls,)}
        except Exception as exc:  # noqa: BLE001 -- per class, never per run
            inputs[cls] = {"__error__": "%s: %s" % (type(exc).__name__, str(exc)[:300])}
    return inputs, stats
