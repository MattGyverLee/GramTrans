"""Deferred Links — plan-time decisions applied once after the leaf walk.

Issue #282 / #290 scaffold; #291 migrates MSA slots (17.1) + InflFeats;
#292 migrates owner feat-strucs + matched NC segments; #293 migrates
LexEntryRef create (C1) + wire (C2 / post-pass A); #294 migrates the
remaining ladder (infl-feat category links, complex TypeRA, struct
FeaturesRS, late rule refs, ref repoint) and retires residual latches.

Hybrid public surface (design-it-twice on #282):

Default path (Preview → Move)
-----------------------------
- ``plan(source, target, scope)`` → ordered ``tuple[DeferredLink, ...]``
- ``apply(links, target, context=...)`` → ``DeferredLinkResult``

Types
-----
- ``DeferredLinkKind`` — enum; declaration order is the intended fixed schedule
- ``DeferredLink`` — one planned deferred-link decision (on ``RunPlan``)
- ``DeferredLinkScope`` — what ``plan`` should gather
- ``DeferredLinkResult`` / ``DeferredLinkFailure`` — apply outcomes on
  ``RunReport``

Power helpers (tests / migration only — not the Preview/Move default path)
--------------------------------------------------------------------------
- ``preview_lines(links)`` — Preview extra-lines section for deferred links
- ``apply_only(links, target, kinds, context=...)`` — apply a subset of kinds
- ``links_from_bindings(...)`` — build links from scoped plan-time binding dicts

Schedule
--------
``SCHEDULE`` is the fixed, live ordered tuple of ``DeferredLinkKind``. After
#294 it covers the full post-leaf Deferred Link ladder; Move post-leaf is
essentially ``apply(plan.deferred_links, target)``. Residual non-link
post-passes (prod-restrict via ``_ensure_171_subpass``, ReferenceForms
completion) stay outside this module.

Apply rules
-----------
- Plan record is authoritative for *what* to wire; live Target GUID lookup
  may obtain objects; no re-decide / source re-walk.
- Partial failure continues the schedule; failures are first-class
  ``DeferredLinkFailure`` records on ``RunReport``.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional, Sequence, Tuple


# ============================================================================
# Types
# ============================================================================

class DeferredLinkKind(enum.Enum):
    """Deferred Link kinds in fixed ladder order (#282).

    Declaration order IS the intended schedule (today's proven post-leaf
    ladder). A kind is LIVE only when it also appears in ``SCHEDULE``.
    """
    #: ``IPartOfSpeech.InflectableFeatsRC`` (issue #133 / #294).
    INFL_FEATURE_LINKS = "infl_feature_links"
    #: Affix MSA ``SlotsRC`` column membership (17.1; #291).
    MSA_SLOTS = "msa_slots"
    #: Affix MSA ``InflFeatsOA`` (#291).
    MSA_INFL_FEATS = "msa_infl_feats"
    #: Owner feature structures (MoStemMsa / MoDerivAffMsa / …; #292).
    OWNER_FEAT_STRUCS = "owner_feat_strucs"
    #: Matched natural-class segment membership (#292).
    MATCHED_NC_SEGMENTS = "matched_nc_segments"
    #: LexEntryRef container create + value merge (C1; #293).
    ENTRYREF_CREATE = "entryref_create"
    #: LexEntryRef component/primary wire (C2 / post-pass A; #293).
    ENTRYREF_WIRE = "entryref_wire"
    #: Complex feature ``TypeRA`` (#294 / #37).
    COMPLEX_FEATURE_TYPE_RA = "complex_feature_type_ra"
    #: Struct-type ``FeaturesRS`` (#294 / #108).
    STRUCT_TYPE_FEATURES_RS = "struct_type_features_rs"
    #: Late rule refs — phon-rule InputPOSesRC, adhoc chains (#294 / #134).
    LATE_RULE_REFS = "late_rule_refs"
    #: Stale reference repoint (#294 / #41).
    REF_REPOINT = "ref_repoint"


#: Live ordered schedule — full Deferred Link ladder after #294.
#: ``plan`` / ``apply`` walk this tuple only.
SCHEDULE: Tuple[DeferredLinkKind, ...] = (
    DeferredLinkKind.INFL_FEATURE_LINKS,
    DeferredLinkKind.MSA_SLOTS,
    DeferredLinkKind.MSA_INFL_FEATS,
    DeferredLinkKind.OWNER_FEAT_STRUCS,
    DeferredLinkKind.MATCHED_NC_SEGMENTS,
    DeferredLinkKind.ENTRYREF_CREATE,
    DeferredLinkKind.ENTRYREF_WIRE,
    DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA,
    DeferredLinkKind.STRUCT_TYPE_FEATURES_RS,
    DeferredLinkKind.LATE_RULE_REFS,
    DeferredLinkKind.REF_REPOINT,
)

#: Synthetic owner for schedule-level Deferred Links that are not per-object
#: decisions (empty infl-feat map still needs reconcile; late rule repair).
_SCHEDULE_INFL_FEATURE_LINKS = "schedule:infl_feature_links"
_SCHEDULE_LATE_RULE_REFS = "schedule:late_rule_refs"
_SCHEDULE_REF_REPOINT = "schedule:ref_repoint"


@dataclass(frozen=True)
class DeferredLinkScope:
    """Bounds what ``plan`` gathers.

    ``kinds`` empty means "every kind in ``SCHEDULE``".
    """
    kinds: tuple = ()  # tuple[DeferredLinkKind, ...]


@dataclass(frozen=True)
class DeferredLink:
    """One planned Deferred Link decision (Preview → ``RunPlan.deferred_links``).

    ``owner_guid`` is the source-side owner whose target counterpart receives
    the link. ``endpoint_guids`` are the source-side far endpoints. ``attr``
    disambiguates owners that carry more than one linkable field (e.g. feature
    structures keyed ``"<guid>|<attr>"``). ``label`` is Preview narration.
    ``payload`` carries kind-specific plan data (e.g. InflFeats structure
    shape) so ``apply`` does not re-walk source.
    """
    kind: DeferredLinkKind
    owner_guid: str
    endpoint_guids: tuple = ()
    label: str = ""
    attr: str = ""
    payload: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.owner_guid:
            raise ValueError("DeferredLink.owner_guid must be non-empty")
        if not isinstance(self.kind, DeferredLinkKind):
            raise TypeError(
                f"DeferredLink.kind must be DeferredLinkKind, got {type(self.kind)!r}"
            )

    def to_dict(self) -> dict:
        """JSON-friendly snapshot row (omit-empty siblings stay empty strings)."""
        row = {
            "kind": self.kind.value,
            "owner_guid": self.owner_guid,
            "endpoint_guids": list(self.endpoint_guids),
            "label": self.label,
            "attr": self.attr,
        }
        if self.payload:
            row["payload"] = dict(self.payload)
        return row

    @classmethod
    def from_dict(cls, data: dict) -> "DeferredLink":
        return cls(
            kind=DeferredLinkKind(data["kind"]),
            owner_guid=data["owner_guid"],
            endpoint_guids=tuple(data.get("endpoint_guids") or ()),
            label=data.get("label", "") or "",
            attr=data.get("attr", "") or "",
            payload=dict(data.get("payload") or {}),
        )


@dataclass(frozen=True)
class DeferredLinkFailure:
    """First-class apply failure for one Deferred Link (#282).

    Continues the schedule; does not abort later links; does not roll back
    earlier writes. Carried on ``RunReport.deferred_link_failures``.
    """
    kind: DeferredLinkKind
    owner_guid: str
    message: str
    exception_type: str = ""
    endpoint_guids: tuple = ()

    def __post_init__(self) -> None:
        if not self.owner_guid:
            raise ValueError("DeferredLinkFailure.owner_guid must be non-empty")
        if not self.message:
            raise ValueError("DeferredLinkFailure.message must be non-empty")

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "owner_guid": self.owner_guid,
            "message": self.message,
            "exception_type": self.exception_type,
            "endpoint_guids": list(self.endpoint_guids),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DeferredLinkFailure":
        return cls(
            kind=DeferredLinkKind(data["kind"]),
            owner_guid=data["owner_guid"],
            message=data["message"],
            exception_type=data.get("exception_type", "") or "",
            endpoint_guids=tuple(data.get("endpoint_guids") or ()),
        )


@dataclass(frozen=True)
class DeferredLinkResult:
    """Aggregate outcome of ``apply`` / ``apply_only`` (also on ``RunReport``).

    ``applied_count`` is successes; ``failures`` are first-class records.
    """
    applied_count: int = 0
    failures: tuple = ()  # tuple[DeferredLinkFailure, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.applied_count, int) or self.applied_count < 0:
            raise ValueError(
                "DeferredLinkResult.applied_count must be a non-negative int, "
                f"got {self.applied_count!r}"
            )

    def to_dict(self) -> dict:
        return {
            "applied_count": self.applied_count,
            "failures": [f.to_dict() for f in self.failures],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DeferredLinkResult":
        return cls(
            applied_count=int(data.get("applied_count", 0) or 0),
            failures=tuple(
                DeferredLinkFailure.from_dict(f)
                for f in (data.get("failures") or ())
            ),
        )


# ============================================================================
# Binding → link converters (Preview + plan)
# ============================================================================

def links_from_bindings(msa_slot_bindings=None, msa_infl_feat_bindings=None,
                        owner_entry=None, *,
                        msa_feat_struc_bindings=None,
                        matched_nc_overwrites=None,
                        entryref_create_bindings=None,
                        lexentry_ref_bindings=None,
                        feature_category_links=None,
                        complex_feature_type_refs=None,
                        struct_type_feature_refs=None,
                        include_late_rule_refs=False,
                        ref_repoint_rows=None,
                        include_ref_repoint=False) -> tuple:
    """Build the ordered Deferred Link tuple from plan-time binding dicts.

    Preview calls this AFTER ``_scope_msa_slot_bindings`` so the links match
    the run's scope. ``owner_entry`` is optional narration only (stored in
    ``payload["entry_guid"]`` for apply-time FR-019 reporting when the plan
    map is absent).

    ``msa_feat_struc_bindings`` (#292) are keyed ``"<owner>|<attr>"`` and carry
    the full structure payload. ``matched_nc_overwrites`` (#292) are the
    NATURAL_KEY ``PhNCSegments`` PlannedOverwrite rows whose SegmentsRC
    membership this run will union after the leaf walk.

    ``entryref_create_bindings`` / ``lexentry_ref_bindings`` (#293) are the
    LexEntryRef C1/C2 stashes gathered by ``_stash_entry_bindings``.

    #294 kwargs: ``feature_category_links``, ``complex_feature_type_refs``,
    ``struct_type_feature_refs``, ``include_late_rule_refs`` (schedule
    sentinel), ``ref_repoint_rows`` / ``include_ref_repoint`` (opt-in #15).
    """
    owners = owner_entry or {}
    links: list = []
    for kind in SCHEDULE:
        if kind is DeferredLinkKind.INFL_FEATURE_LINKS:
            # ``None`` = kind not gathered this call; empty dict = still run
            # the pass + reconcile (parity with former ``_ensure_infl_*``).
            if feature_category_links is None:
                continue
            if not feature_category_links:
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=_SCHEDULE_INFL_FEATURE_LINKS,
                    endpoint_guids=(),
                    label="InflectableFeatsRC",
                    attr="InflectableFeatsRC",
                    payload={"bindings": {}},
                ))
                continue
            for pos_guid, feats in feature_category_links.items():
                if not pos_guid:
                    continue
                ends = tuple(
                    str(f) for f in (feats or ()) if f)
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(pos_guid),
                    endpoint_guids=ends,
                    label="InflectableFeatsRC",
                    attr="InflectableFeatsRC",
                    payload={"features": list(ends)},
                ))
        elif kind is DeferredLinkKind.MSA_SLOTS:
            for msa_guid, slots in (msa_slot_bindings or {}).items():
                if not msa_guid or not slots:
                    continue
                entry = owners.get(msa_guid, "") or owners.get(
                    str(msa_guid).lower(), "")
                payload = {"entry_guid": entry} if entry else {}
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(msa_guid),
                    endpoint_guids=tuple(slots),
                    label="SlotsRC",
                    attr="SlotsRC",
                    payload=payload,
                ))
        elif kind is DeferredLinkKind.MSA_INFL_FEATS:
            for msa_guid, binding in (msa_infl_feat_bindings or {}).items():
                if not msa_guid or not binding:
                    continue
                entry = owners.get(msa_guid, "") or owners.get(
                    str(msa_guid).lower(), "")
                payload = dict(binding)
                if entry and "entry_guid" not in payload:
                    payload["entry_guid"] = entry
                ends = _feat_struc_endpoint_guids(binding)
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(msa_guid),
                    endpoint_guids=ends,
                    label="InflFeatsOA",
                    attr="InflFeatsOA",
                    payload=payload,
                ))
        elif kind is DeferredLinkKind.OWNER_FEAT_STRUCS:
            for key, binding in (msa_feat_struc_bindings or {}).items():
                if not binding:
                    continue
                owner_guid = binding.get("owner_guid") or ""
                attr = binding.get("attr") or ""
                if not owner_guid:
                    # Keep producer defects visible: emit with the map key.
                    owner_guid = str(key).split("|", 1)[0] if key else ""
                if not owner_guid:
                    continue
                entry = owners.get(owner_guid, "") or owners.get(
                    str(owner_guid).lower(), "")
                payload = dict(binding)
                if entry and "entry_guid" not in payload:
                    payload["entry_guid"] = entry
                if key and "binding_key" not in payload:
                    payload["binding_key"] = str(key)
                ends = _feat_struc_endpoint_guids(binding)
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(owner_guid),
                    endpoint_guids=ends,
                    label=attr or "feat_struc",
                    attr=attr,
                    payload=payload,
                ))
        elif kind is DeferredLinkKind.MATCHED_NC_SEGMENTS:
            for ov in _iter_matched_nc_overwrites(matched_nc_overwrites):
                src = getattr(ov, "source_guid", "") or ""
                tgt = getattr(ov, "target_guid", "") or ""
                if not src or not tgt:
                    continue
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(src),
                    endpoint_guids=(),
                    label="SegmentsRC",
                    attr="SegmentsRC",
                    payload={
                        "target_guid": str(tgt),
                        "object_class": "PhNCSegments",
                        "match_via": getattr(ov, "match_via", "") or "",
                    },
                ))
        elif kind is DeferredLinkKind.ENTRYREF_CREATE:
            for entry_guid, records in (entryref_create_bindings or {}).items():
                if not entry_guid or not records:
                    continue
                ends = tuple(
                    str(rec.get("ref_guid"))
                    for rec in records
                    if isinstance(rec, dict) and rec.get("ref_guid")
                )
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(entry_guid),
                    endpoint_guids=ends,
                    label="EntryRefsOS",
                    attr="EntryRefsOS",
                    payload={"records": _entryref_records_payload(records)},
                ))
        elif kind is DeferredLinkKind.ENTRYREF_WIRE:
            create_map = entryref_create_bindings or {}
            wire_map = lexentry_ref_bindings or {}
            # Emit a wire link for every entry that has either a union wire
            # dict or per-ref create records (C2 prefers the latter).
            owners_seen = set()
            for entry_guid in list(wire_map) + list(create_map):
                if not entry_guid or entry_guid in owners_seen:
                    continue
                owners_seen.add(entry_guid)
                wire = wire_map.get(entry_guid) or {}
                records = create_map.get(entry_guid) or ()
                ends = _entryref_wire_endpoints(wire, records)
                if not ends and not records and not wire:
                    continue
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(entry_guid),
                    endpoint_guids=ends,
                    label="ComponentLexemesRS",
                    attr="ComponentLexemesRS",
                    payload={
                        "wire": _entryref_wire_payload(wire),
                        "records": _entryref_records_payload(records),
                    },
                ))
        elif kind is DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA:
            for feat_guid, type_guid in (complex_feature_type_refs or {}).items():
                if not feat_guid or not type_guid:
                    continue
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(feat_guid),
                    endpoint_guids=(str(type_guid),),
                    label="TypeRA",
                    attr="TypeRA",
                    payload={"type_guid": str(type_guid)},
                ))
        elif kind is DeferredLinkKind.STRUCT_TYPE_FEATURES_RS:
            for type_guid, ref in (struct_type_feature_refs or {}).items():
                if not type_guid or not isinstance(ref, dict):
                    continue
                members = ref.get("members") or ()
                ends = tuple(
                    str(m[0]) if isinstance(m, (tuple, list)) and m
                    else str(m)
                    for m in members if m
                )
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(type_guid),
                    endpoint_guids=ends,
                    label=ref.get("label") or "FeaturesRS",
                    attr="FeaturesRS",
                    payload={
                        "system": ref.get("system") or "",
                        "label": ref.get("label") or "",
                        "members": [
                            [str(m[0]), str(m[1]) if len(m) > 1 else ""]
                            if isinstance(m, (tuple, list)) else [str(m), ""]
                            for m in members
                        ],
                    },
                ))
        elif kind is DeferredLinkKind.LATE_RULE_REFS:
            if not include_late_rule_refs:
                continue
            links.append(DeferredLink(
                kind=kind,
                owner_guid=_SCHEDULE_LATE_RULE_REFS,
                endpoint_guids=(),
                label="late rule refs",
                attr="",
                payload={},
            ))
        elif kind is DeferredLinkKind.REF_REPOINT:
            if not include_ref_repoint:
                continue
            rows = list(ref_repoint_rows or ())
            if not rows:
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=_SCHEDULE_REF_REPOINT,
                    endpoint_guids=(),
                    label="stale-reference repoint",
                    attr="",
                    payload={"rows": []},
                ))
                continue
            for row in rows:
                # ``compute_ref_repoints`` →
                # (guid, label, outcome, referent, tgt, field); 5-tuples
                # from older callers default to the P1 field.
                try:
                    guid, label, outcome, referent = row[:4]
                    field = row[5] if len(row) > 5 else "MsEnvPartOfSpeechRA"
                except (TypeError, ValueError, IndexError):
                    continue
                if not guid:
                    continue
                end = ""
                if referent is not None:
                    end = _guid_ish(referent)
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(guid),
                    endpoint_guids=(end,) if end else (),
                    label=str(label or "") or str(field),
                    attr=str(field),
                    payload={"outcome": str(outcome or "")},
                ))
    return tuple(links)


def _guid_ish(item) -> str:
    """Best-effort GUID string from a live LCM item or a plain guid str."""
    if item is None:
        return ""
    if isinstance(item, str):
        return item
    for attr in ("guid", "Guid"):
        val = getattr(item, attr, None)
        if val is not None and str(val):
            return str(val)
    return ""


def _entryref_records_payload(records) -> list:
    """Snapshot-safe copies of per-ref create records (live type objs → GUIDs).

    Apply prefers the live ``plan.entryref_create_bindings`` records when the
    run context still carries them (C3 needs source ILexEntryType objects).
    Payload copies keep Preview / snapshots JSON-friendly.
    """
    out = []
    for rec in records or ():
        if not isinstance(rec, dict):
            continue
        out.append({
            "ref_guid": rec.get("ref_guid") or "",
            "ref_type": rec.get("ref_type"),
            "components": list(rec.get("components") or ()),
            "primaries": list(rec.get("primaries") or ()),
            "show_complex_forms_in": list(
                rec.get("show_complex_forms_in") or ()),
            "hide_minor_entry": rec.get("hide_minor_entry"),
            "summary": dict(rec.get("summary") or {}),
            "variant_entry_types": [
                g for g in (_guid_ish(x) for x in
                            (rec.get("variant_entry_types") or ()))
                if g
            ],
            "complex_entry_types": [
                g for g in (_guid_ish(x) for x in
                            (rec.get("complex_entry_types") or ()))
                if g
            ],
        })
    return out


def _entryref_wire_payload(wire) -> dict:
    if not isinstance(wire, dict):
        return {}
    return {
        "ComponentLexemesRS": list(wire.get("ComponentLexemesRS") or ()),
        "PrimaryLexemesRS": list(wire.get("PrimaryLexemesRS") or ()),
        "ShowComplexFormsInRS": list(wire.get("ShowComplexFormsInRS") or ()),
    }


def _entryref_wire_endpoints(wire, records) -> tuple:
    ends = []
    seen = set()
    for guid in list((wire or {}).get("ComponentLexemesRS") or ()) + list(
            (wire or {}).get("PrimaryLexemesRS") or ()) + list(
            (wire or {}).get("ShowComplexFormsInRS") or ()):
        g = str(guid) if guid else ""
        if g and g not in seen:
            seen.add(g)
            ends.append(g)
    for rec in records or ():
        if not isinstance(rec, dict):
            continue
        for key in ("components", "primaries", "show_complex_forms_in"):
            for guid in rec.get(key) or ():
                g = str(guid) if guid else ""
                if g and g not in seen:
                    seen.add(g)
                    ends.append(g)
    return tuple(ends)


def _feat_struc_endpoint_guids(binding: dict) -> tuple:
    """Stable Preview endpoints: feature/value GUIDs from feat-struc specs."""
    ends = []
    for spec in (binding.get("specs") or ()):
        if not isinstance(spec, dict):
            continue
        feat = spec.get("feature") or ""
        val = spec.get("value") or ""
        if feat:
            ends.append(str(feat))
        if val:
            ends.append(str(val))
        nested = spec.get("nested")
        if isinstance(nested, dict):
            ends.extend(_feat_struc_endpoint_guids(nested))
    return tuple(ends)


# Back-compat alias used by older #291 call sites / tests.
_infl_feat_endpoint_guids = _feat_struc_endpoint_guids


def _iter_matched_nc_overwrites(overwrites) -> list:
    """NATURAL_KEY ``PhNCSegments`` overwrites that decide matched-NC wiring."""
    if not overwrites:
        return []
    if __package__:
        from .models import GrammarCategory, MatchBasis
    else:
        from models import GrammarCategory, MatchBasis  # type: ignore
    matched = []
    for ov in overwrites:
        if getattr(ov, "category", None) is not GrammarCategory.NATURAL_CLASSES:
            continue
        basis = getattr(ov, "match_basis", None)
        if getattr(basis, "basis", None) is not MatchBasis.NATURAL_KEY:
            continue
        if getattr(basis, "object_class", "") != "PhNCSegments":
            continue
        if not getattr(ov, "target_guid", ""):
            continue
        matched.append(ov)
    return matched


def _active_kinds(scope: Optional[DeferredLinkScope]) -> tuple:
    if scope is None or not scope.kinds:
        return SCHEDULE
    wanted = frozenset(scope.kinds)
    return tuple(k for k in SCHEDULE if k in wanted)


# ============================================================================
# Default path
# ============================================================================

def plan(source: Any, target: Any,
         scope: Optional[DeferredLinkScope] = None) -> tuple:
    """Gather Deferred Link decisions for Preview.

    Walks source via the existing populate helpers (no re-decide later).
    ``target`` is unused for #291/#292/#293 kinds (live lookup happens at
    apply). Matched-NC and LexEntryRef links need Preview-time stashes /
    PlannedOverwrite rows; stand-alone ``plan()`` cannot invent those, so
    those kinds stay empty unless Preview passes them into
    ``links_from_bindings``.
    """
    del target  # apply does live Target GUID lookup; plan does not need it
    kinds = _active_kinds(scope)
    if not kinds:
        return ()

    slot_bindings: dict = {}
    infl_bindings: dict = {}
    feat_bindings: dict = {}
    owner_entry: dict = {}

    # Local import: preview ↔ deferred_links would cycle at module load.
    if __package__:
        from . import preview as _preview
    else:
        import preview as _preview  # type: ignore

    if DeferredLinkKind.MSA_SLOTS in kinds:
        _preview._populate_msa_slot_bindings(source, slot_bindings)
    if DeferredLinkKind.MSA_INFL_FEATS in kinds:
        _preview._populate_msa_infl_feat_bindings(source, infl_bindings)
    if DeferredLinkKind.OWNER_FEAT_STRUCS in kinds:
        _preview._populate_msa_feat_struc_bindings(source, feat_bindings)
    if slot_bindings or infl_bindings or feat_bindings:
        _preview._populate_msa_owner_entry(source, owner_entry)

    # Only emit kinds that are active for this scope.
    all_links = links_from_bindings(
        slot_bindings, infl_bindings, owner_entry,
        msa_feat_struc_bindings=feat_bindings,
        matched_nc_overwrites=None,
        entryref_create_bindings=None,
        lexentry_ref_bindings=None,
    )
    if kinds == SCHEDULE:
        return all_links
    wanted = frozenset(kinds)
    return tuple(link for link in all_links if link.kind in wanted)


def apply(links: Sequence[DeferredLink], target: Any,
          context: Any = None) -> DeferredLinkResult:
    """Apply planned Deferred Links once after the leaf walk (Move).

    ``context`` (optional) carries ``_run_plan`` for identity_remap /
    msa_owner_entry and the AffixSlotLinkRecord collector. Plan records on
    ``links`` are authoritative for *what* to wire.
    """
    if not links:
        return DeferredLinkResult()

    if __package__:
        from . import categories as _cats
    else:
        import categories as _cats  # type: ignore

    plan_obj = getattr(context, "_run_plan", None) if context is not None else None
    remap = (getattr(plan_obj, "identity_remap", None) or {}) if plan_obj else {}
    owners = {}
    if plan_obj is not None:
        owners = dict(getattr(plan_obj, "msa_owner_entry", None) or {})

    applied = 0
    failures: list = []
    skips_out: list = []

    for kind in SCHEDULE:
        kind_links = tuple(link for link in links if link.kind is kind)
        if not kind_links:
            continue
        try:
            if kind is DeferredLinkKind.MSA_SLOTS:
                n, fails, skips = _apply_msa_slots(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.MSA_INFL_FEATS:
                n, fails, skips = _apply_msa_infl_feats(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.OWNER_FEAT_STRUCS:
                n, fails, skips = _apply_owner_feat_strucs(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.MATCHED_NC_SEGMENTS:
                n, fails, skips = _apply_matched_nc_segments(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.ENTRYREF_CREATE:
                n, fails, skips = _apply_entryref_create(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.ENTRYREF_WIRE:
                n, fails, skips = _apply_entryref_wire(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.INFL_FEATURE_LINKS:
                n, fails, skips = _apply_infl_feature_links(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA:
                n, fails, skips = _apply_complex_feature_type_ra(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.STRUCT_TYPE_FEATURES_RS:
                n, fails, skips = _apply_struct_type_features_rs(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.LATE_RULE_REFS:
                n, fails, skips = _apply_late_rule_refs(
                    kind_links, target, context, remap, owners, _cats)
            elif kind is DeferredLinkKind.REF_REPOINT:
                n, fails, skips = _apply_ref_repoint(
                    kind_links, target, context, remap, owners, _cats)
            else:
                continue
            applied += n
            failures.extend(fails)
            skips_out.extend(skips)
        except Exception as exc:  # noqa: BLE001 -- continue schedule
            for link in kind_links:
                failures.append(DeferredLinkFailure(
                    kind=kind,
                    owner_guid=link.owner_guid,
                    message=f"{type(exc).__name__}: {exc}",
                    exception_type=type(exc).__name__,
                    endpoint_guids=link.endpoint_guids,
                ))

    # Fold legacy Skip objects into the execute-time skip collector when
    # present, so FR-019 / skip counters stay continuous during migration.
    if skips_out and context is not None:
        exec_skips = getattr(context, "_exec_skips", None)
        if exec_skips is not None:
            try:
                exec_skips.extend(skips_out)
            except (AttributeError, TypeError):
                pass

    return DeferredLinkResult(
        applied_count=applied,
        failures=tuple(failures),
    )


def _wire_plan(bindings_attr: str, bindings: dict, remap: dict, owners: dict,
               **extra):
    """Minimal plan stand-in for the categories wire helpers."""
    from types import SimpleNamespace
    ns = {
        "msa_slot_bindings": {},
        "msa_infl_feat_bindings": {},
        "msa_feat_struc_bindings": {},
        "overwrites": (),
        "identity_remap": remap,
        "msa_owner_entry": owners,
    }
    ns[bindings_attr] = bindings
    ns.update(extra)
    return SimpleNamespace(**ns)


def _apply_msa_slots(links, target, context, remap, owners, cats):
    bindings = {}
    link_owners = dict(owners)
    for link in links:
        bindings[link.owner_guid] = list(link.endpoint_guids)
        entry = (link.payload or {}).get("entry_guid") or ""
        if entry and link.owner_guid not in link_owners:
            link_owners[link.owner_guid] = entry
    wire_plan = _wire_plan(
        "msa_slot_bindings", bindings, remap, link_owners)
    skips = cats._wire_msa_slots(context, target, wire_plan)
    fails = _failures_from_skips(
        DeferredLinkKind.MSA_SLOTS, skips, links)
    # Count LINKED records as applied when the collector is present; else
    # every link that did not produce a failure.
    applied = _count_applied_slots(context, links, fails)
    return applied, fails, list(skips or ())


def _apply_msa_infl_feats(links, target, context, remap, owners, cats):
    bindings = {}
    link_owners = dict(owners)
    for link in links:
        payload = dict(link.payload or {})
        entry = payload.pop("entry_guid", "") or ""
        payload.pop("binding_key", None)
        bindings[link.owner_guid] = payload
        if entry and link.owner_guid not in link_owners:
            link_owners[link.owner_guid] = entry
    wire_plan = _wire_plan(
        "msa_infl_feat_bindings", bindings, remap, link_owners)
    skips = cats._wire_msa_infl_feats(context, target, wire_plan)
    fails = _failures_from_skips(
        DeferredLinkKind.MSA_INFL_FEATS, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _apply_owner_feat_strucs(links, target, context, remap, owners, cats):
    """Reconstruct ``msa_feat_struc_bindings`` from plan records and wire once."""
    bindings = {}
    link_owners = dict(owners)
    for link in links:
        payload = dict(link.payload or {})
        entry = payload.pop("entry_guid", "") or ""
        key = payload.pop("binding_key", "") or ""
        attr = link.attr or payload.get("attr") or ""
        if attr and "attr" not in payload:
            payload["attr"] = attr
        if "owner_guid" not in payload:
            payload["owner_guid"] = link.owner_guid
        if not key:
            key = f"{link.owner_guid}|{attr}" if attr else link.owner_guid
        bindings[key] = payload
        if entry and link.owner_guid not in link_owners:
            link_owners[link.owner_guid] = entry
    wire_plan = _wire_plan(
        "msa_feat_struc_bindings", bindings, remap, link_owners)
    skips = cats._wire_owner_feat_strucs(context, target, wire_plan)
    fails = _failures_from_skips(
        DeferredLinkKind.OWNER_FEAT_STRUCS, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _apply_matched_nc_segments(links, target, context, remap, owners, cats):
    """Apply matched-NC membership from plan records (no re-decide)."""
    del remap, owners  # NC wire uses source walk + destination target_guid
    from types import SimpleNamespace
    if __package__:
        from .models import GrammarCategory, MatchBasis
    else:
        from models import GrammarCategory, MatchBasis  # type: ignore
    overwrites = []
    for link in links:
        tgt = (link.payload or {}).get("target_guid") or ""
        if not tgt:
            continue
        # Duck shape `_wire_matched_nc_segments` reads via getattr — avoid
        # reconstructing a full PlannedOverwrite / MatchBasisRecord.
        overwrites.append(SimpleNamespace(
            category=GrammarCategory.NATURAL_CLASSES,
            source_guid=link.owner_guid,
            target_guid=str(tgt),
            match_via=(link.payload or {}).get("match_via") or "natural_key",
            match_basis=SimpleNamespace(
                basis=MatchBasis.NATURAL_KEY,
                object_class="PhNCSegments",
            ),
        ))
    wire_plan = _wire_plan(
        "msa_feat_struc_bindings", {}, {}, {},
        overwrites=tuple(overwrites),
    )
    skips = cats._wire_matched_nc_segments(context, target, wire_plan)
    fails = _failures_from_skips(
        DeferredLinkKind.MATCHED_NC_SEGMENTS, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _entryref_run_plan(context, remap, *, create_bindings=None,
                       wire_bindings=None):
    """Thin plan stand-in for ``_run_entryref_create_pass`` / ``_run_post_pass_a``.

    Prefer live plan stashes for C3 entry-type objects when the owner is in
    ``create_bindings`` already on the real plan; otherwise use the
    reconstructed maps from Deferred Link payloads.
    """
    from types import SimpleNamespace
    plan = getattr(context, "_run_plan", None) if context is not None else None
    live_create = (
        getattr(plan, "entryref_create_bindings", None) or {}) if plan else {}
    live_wire = (
        getattr(plan, "lexentry_ref_bindings", None) or {}) if plan else {}
    live_remap = (
        getattr(plan, "identity_remap", None) or {}) if plan else {}
    in_plan = (
        getattr(plan, "in_plan_entries", None) if plan is not None else None)

    merged_create = dict(create_bindings or {})
    # Prefer live records (source ILexEntryType objects) when present.
    for owner, records in live_create.items():
        if owner in merged_create and records:
            merged_create[owner] = list(records)
    merged_wire = dict(wire_bindings if wire_bindings is not None else live_wire)
    return SimpleNamespace(
        entryref_create_bindings=merged_create,
        lexentry_ref_bindings=merged_wire,
        identity_remap=dict(remap or live_remap or {}),
        in_plan_entries=in_plan,
    )


def _swap_run_plan(context, new_plan):
    """Context manager: point ``context._run_plan`` at ``new_plan``, then restore."""
    from contextlib import contextmanager

    @contextmanager
    def _cm():
        if context is None:
            yield new_plan
            return
        prev = getattr(context, "_run_plan", None)
        try:
            object.__setattr__(context, "_run_plan", new_plan)
        except (AttributeError, TypeError):
            try:
                context._run_plan = new_plan
            except Exception:  # noqa: BLE001
                pass
        try:
            yield new_plan
        finally:
            try:
                object.__setattr__(context, "_run_plan", prev)
            except (AttributeError, TypeError):
                try:
                    context._run_plan = prev
                except Exception:  # noqa: BLE001
                    pass

    return _cm()


def _apply_entryref_create(links, target, context, remap, owners, cats):
    """C1: create LexEntryRef containers + value merge from plan records."""
    del owners
    create_bindings = {}
    for link in links:
        records = (link.payload or {}).get("records")
        if records is None:
            continue
        create_bindings[link.owner_guid] = list(records)
    wire_plan = _entryref_run_plan(
        context, remap, create_bindings=create_bindings, wire_bindings={})
    with _swap_run_plan(context, wire_plan):
        skips = cats._run_entryref_create_pass(context, target, None)
    fails = _failures_from_skips(
        DeferredLinkKind.ENTRYREF_CREATE, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _apply_entryref_wire(links, target, context, remap, owners, cats):
    """C2: wire Component/Primary/ShowComplexFormsIn from plan records."""
    del owners
    create_bindings = {}
    wire_bindings = {}
    for link in links:
        payload = link.payload or {}
        records = payload.get("records")
        wire = payload.get("wire")
        if records is not None:
            create_bindings[link.owner_guid] = list(records)
        if wire is not None:
            wire_bindings[link.owner_guid] = dict(wire)
        elif link.owner_guid not in wire_bindings:
            # Ensure C2 iterates this owner even when only per-ref records
            # exist (union dict empty → per_ref path still runs).
            wire_bindings[link.owner_guid] = {
                "ComponentLexemesRS": [],
                "PrimaryLexemesRS": [],
            }
    wire_plan = _entryref_run_plan(
        context, remap,
        create_bindings=create_bindings,
        wire_bindings=wire_bindings,
    )
    with _swap_run_plan(context, wire_plan):
        skips = cats._run_post_pass_a(context, target, None)
    fails = _failures_from_skips(
        DeferredLinkKind.ENTRYREF_WIRE, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _patch_plan_attr(context, attr, value):
    """Temporarily set ``context._run_plan.<attr>`` (and restore after)."""
    from contextlib import contextmanager

    @contextmanager
    def _cm():
        plan = getattr(context, "_run_plan", None) if context is not None else None
        if plan is None:
            yield None
            return
        prev = getattr(plan, attr, None)
        try:
            try:
                object.__setattr__(plan, attr, value)
            except (AttributeError, TypeError):
                setattr(plan, attr, value)
            yield plan
        finally:
            try:
                object.__setattr__(plan, attr, prev)
            except (AttributeError, TypeError):
                try:
                    setattr(plan, attr, prev)
                except Exception:  # noqa: BLE001
                    pass

    return _cm()


def _apply_infl_feature_links(links, target, context, remap, owners, cats):
    """Wire POS InflectableFeatsRC + reconcile deferred pairs (#133 / #294)."""
    del remap, owners
    plan = getattr(context, "_run_plan", None) if context is not None else None
    if plan is None:
        cause = ("the InflectableFeatsRC link pass did not run: the run has "
                 "no RunPlan, so there is no link map to write from")
        try:
            cats._reconcile_deferred_infl_pairs(context, cause)
        except Exception:  # noqa: BLE001
            pass
        fails = [DeferredLinkFailure(
            kind=DeferredLinkKind.INFL_FEATURE_LINKS,
            owner_guid=link.owner_guid,
            message=cause,
            endpoint_guids=link.endpoint_guids,
        ) for link in links]
        if not fails:
            fails = [DeferredLinkFailure(
                kind=DeferredLinkKind.INFL_FEATURE_LINKS,
                owner_guid=_SCHEDULE_INFL_FEATURE_LINKS,
                message=cause,
            )]
        return 0, fails, []
    bindings = {}
    for link in links:
        if link.owner_guid == _SCHEDULE_INFL_FEATURE_LINKS:
            continue
        feats = list((link.payload or {}).get("features") or link.endpoint_guids)
        bindings[link.owner_guid] = feats
    tag = getattr(context, "_import_residue_tag", None) if context else None
    skips = []
    cause = None
    try:
        with _patch_plan_attr(context, "feature_category_links", bindings):
            skips = cats._run_infl_feature_link_pass(context, target, tag) or []
    except Exception as exc:  # noqa: BLE001 -- reconcile still must run
        cause = (f"the InflectableFeatsRC link pass raised "
                 f"{type(exc).__name__}: {exc}")
        skips = list(
            getattr(context, "_infl_feature_link_skips_stash", None) or [])
        try:
            object.__setattr__(context, "_infl_feature_link_skips_stash", None)
        except (AttributeError, TypeError):
            pass
        fails = [DeferredLinkFailure(
            kind=DeferredLinkKind.INFL_FEATURE_LINKS,
            owner_guid=link.owner_guid,
            message=cause,
            exception_type=type(exc).__name__,
            endpoint_guids=link.endpoint_guids,
        ) for link in links]
        try:
            cats._reconcile_deferred_infl_pairs(context, cause)
        except Exception:  # noqa: BLE001
            pass
        return 0, fails, list(skips)
    try:
        cats._reconcile_deferred_infl_pairs(context, cause)
    except Exception as exc:  # noqa: BLE001
        fails = _failures_from_skips(
            DeferredLinkKind.INFL_FEATURE_LINKS, skips, links)
        fails.append(DeferredLinkFailure(
            kind=DeferredLinkKind.INFL_FEATURE_LINKS,
            owner_guid=_SCHEDULE_INFL_FEATURE_LINKS,
            message=f"reconcile raised {type(exc).__name__}: {exc}",
            exception_type=type(exc).__name__,
        ))
        return 0, fails, list(skips)
    fails = _failures_from_skips(
        DeferredLinkKind.INFL_FEATURE_LINKS, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips)


def _apply_complex_feature_type_ra(links, target, context, remap, owners, cats):
    """Wire IFsComplexFeature.TypeRA from plan records (#37 / #294)."""
    del remap, owners
    refs = {}
    for link in links:
        type_guid = (link.payload or {}).get("type_guid") or (
            link.endpoint_guids[0] if link.endpoint_guids else "")
        if type_guid:
            refs[link.owner_guid] = str(type_guid)
    with _patch_plan_attr(context, "complex_feature_type_refs", refs):
        skips = cats._run_complex_feature_type_ra_pass(context, target)
    fails = _failures_from_skips(
        DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _apply_struct_type_features_rs(links, target, context, remap, owners, cats):
    """Repair IFsFeatStrucType.FeaturesRS from plan records (#108 / #294)."""
    del remap, owners
    refs = {}
    for link in links:
        payload = dict(link.payload or {})
        members = payload.get("members") or []
        refs[link.owner_guid] = {
            "system": payload.get("system") or "",
            "label": payload.get("label") or link.label or "",
            "members": tuple(
                (str(m[0]), str(m[1]) if len(m) > 1 else "")
                if isinstance(m, (list, tuple)) else (str(m), "")
                for m in members
            ),
        }
    with _patch_plan_attr(context, "struct_type_feature_refs", refs):
        skips = cats._run_struct_type_features_rs_pass(context, target)
    fails = _failures_from_skips(
        DeferredLinkKind.STRUCT_TYPE_FEATURES_RS, skips, links)
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _apply_late_rule_refs(links, target, context, remap, owners, cats):
    """Phon-rule InputPOSesRC + adhoc chains repair (#134 / #294)."""
    del remap, owners
    skips = cats._run_late_rule_ref_repair_pass(context, target)
    # Pass-level sentinel absorbs skips whose source_guid is empty.
    index_links = tuple(links) + (DeferredLink(
        kind=DeferredLinkKind.LATE_RULE_REFS,
        owner_guid=_SCHEDULE_LATE_RULE_REFS,
    ),)
    fails = []
    for skip in skips or ():
        guid = getattr(skip, "source_guid", "") or ""
        detail = getattr(skip, "detail", "") or "late rule ref unresolved"
        owner = guid or _SCHEDULE_LATE_RULE_REFS
        fails.append(DeferredLinkFailure(
            kind=DeferredLinkKind.LATE_RULE_REFS,
            owner_guid=owner,
            message=detail,
            exception_type="",
            endpoint_guids=(),
        ))
    del index_links  # documentation: sentinel is the fallback owner above
    applied = 0 if fails else 1
    return applied, fails, list(skips or ())


def _apply_ref_repoint(links, target, context, remap, owners, cats):
    """Opt-in stale-reference re-point (#15 / #294): allow-listed allomorph RAs."""
    del remap, owners
    plan = getattr(context, "_run_plan", None) if context is not None else None
    if not getattr(getattr(plan, "selection", None), "repoint_stale_refs", False):
        return 0, [], []
    skips = cats._run_ref_repoint_pass(context, target)
    fails = _failures_from_skips(
        DeferredLinkKind.REF_REPOINT, skips, links)
    # Also map skips whose source_guid is an allomorph onto schedule sentinel.
    if not fails and skips:
        fails = _failures_from_skips(
            DeferredLinkKind.REF_REPOINT, skips,
            links + (DeferredLink(
                kind=DeferredLinkKind.REF_REPOINT,
                owner_guid=_SCHEDULE_REF_REPOINT,
            ),))
    failed_owners = {f.owner_guid for f in fails}
    applied = sum(1 for link in links if link.owner_guid not in failed_owners)
    return applied, fails, list(skips or ())


def _failures_from_skips(kind, skips, links) -> list:
    """Map categories Skip rows to DeferredLinkFailure (best-effort)."""
    by_owner = {link.owner_guid: link for link in links}
    # Also index by endpoint so slot-guid skips can find their MSA link.
    by_endpoint = {}
    for link in links:
        for ep in link.endpoint_guids:
            by_endpoint[ep] = link
    fails = []
    seen = set()
    for skip in skips or ():
        guid = getattr(skip, "source_guid", "") or ""
        link = by_owner.get(guid) or by_endpoint.get(guid)
        owner = link.owner_guid if link is not None else guid
        key = (owner, guid, getattr(skip, "detail", "") or "")
        if key in seen:
            continue
        seen.add(key)
        if not owner:
            continue
        detail = getattr(skip, "detail", "") or "deferred link unresolved"
        fails.append(DeferredLinkFailure(
            kind=kind,
            owner_guid=owner,
            message=detail,
            exception_type="",
            endpoint_guids=link.endpoint_guids if link is not None else (),
        ))
    return fails


def _count_applied_slots(context, links, fails) -> int:
    failed_owners = {f.owner_guid for f in fails}
    records = list(getattr(context, "_affix_slot_links", []) or []) if context else []
    if records:
        owners = {link.owner_guid for link in links}
        linked = 0
        for rec in records:
            msa = getattr(rec, "msa_guid", "") or ""
            if msa not in owners:
                continue
            outcome = getattr(rec, "outcome", None)
            name = getattr(outcome, "name", None)
            value = getattr(outcome, "value", outcome)
            if name == "LINKED" or value == "linked":
                linked += 1
        if linked:
            return linked
    return sum(1 for link in links if link.owner_guid not in failed_owners)


# ============================================================================
# Power helpers (tests / migration)
# ============================================================================

def preview_lines(links: Sequence[DeferredLink]) -> list:
    """Preview extra-lines section for Deferred Links."""
    if not links:
        return []
    lines = []
    for link in links:
        ends = ",".join(link.endpoint_guids) if link.endpoint_guids else "-"
        attr = f" attr={link.attr}" if link.attr else ""
        label = f" {link.label}" if link.label else ""
        lines.append(
            f"[deferred] {link.kind.value} owner={link.owner_guid} "
            f"endpoints={ends}{attr}{label}"
        )
    return lines


def apply_only(links: Sequence[DeferredLink], target: Any,
               kinds: Iterable[DeferredLinkKind],
               context: Any = None) -> DeferredLinkResult:
    """Apply only the named kinds (tests / migration)."""
    wanted = frozenset(kinds)
    subset = tuple(link for link in links if link.kind in wanted)
    return apply(subset, target, context=context)


# ============================================================================
# Snapshot helpers (RunPlan / RunReport JSON)
# ============================================================================

def links_to_snapshot(links: Sequence[DeferredLink]) -> list:
    """Serialize an ordered deferred-link tuple for snapshot JSON."""
    return [link.to_dict() for link in links]


def links_from_snapshot(rows: Sequence[dict]) -> tuple:
    """Deserialize snapshot rows back to an ordered ``DeferredLink`` tuple."""
    return tuple(DeferredLink.from_dict(row) for row in rows)
