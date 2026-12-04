"""Deferred Links — plan-time decisions applied once after the leaf walk.

Issue #282 / #290 scaffold; #291 migrates MSA slots (17.1) + InflFeats.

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
``SCHEDULE`` is the fixed, live ordered tuple of ``DeferredLinkKind``. #291
adds ``MSA_SLOTS`` and ``MSA_INFL_FEATS``. Later tickets (#292–#294) grow it
further; dual fire remains only for not-yet-migrated passes.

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
    #: LexEntryRef create + wire (#293).
    ENTRYREF = "entryref"
    #: Complex feature ``TypeRA`` (#294 / #37).
    COMPLEX_FEATURE_TYPE_RA = "complex_feature_type_ra"
    #: Struct-type ``FeaturesRS`` (#294 / #108).
    STRUCT_TYPE_FEATURES_RS = "struct_type_features_rs"
    #: Late rule refs — phon-rule InputPOSesRC, adhoc chains (#294 / #134).
    LATE_RULE_REFS = "late_rule_refs"
    #: Stale reference repoint (#294 / #41).
    REF_REPOINT = "ref_repoint"


#: Live ordered schedule. #291: slots + InflFeats. ``plan`` / ``apply`` walk
#: this tuple only — enum members not listed here stay inert.
SCHEDULE: Tuple[DeferredLinkKind, ...] = (
    DeferredLinkKind.MSA_SLOTS,
    DeferredLinkKind.MSA_INFL_FEATS,
)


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
                        owner_entry=None) -> tuple:
    """Build the ordered Deferred Link tuple from plan-time binding dicts.

    Preview calls this AFTER ``_scope_msa_slot_bindings`` so the links match
    the run's scope. ``owner_entry`` is optional narration only (stored in
    ``payload["entry_guid"]`` for apply-time FR-019 reporting when the plan
    map is absent).
    """
    owners = owner_entry or {}
    links: list = []
    for kind in SCHEDULE:
        if kind is DeferredLinkKind.MSA_SLOTS:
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
                ends = _infl_feat_endpoint_guids(binding)
                links.append(DeferredLink(
                    kind=kind,
                    owner_guid=str(msa_guid),
                    endpoint_guids=ends,
                    label="InflFeatsOA",
                    attr="InflFeatsOA",
                    payload=payload,
                ))
    return tuple(links)


def _infl_feat_endpoint_guids(binding: dict) -> tuple:
    """Stable Preview endpoints: feature/value GUIDs from InflFeats specs."""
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
    return tuple(ends)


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
    ``target`` is unused for #291 kinds (live lookup happens at apply).
    """
    del target  # apply does live Target GUID lookup; plan does not need it
    kinds = _active_kinds(scope)
    if not kinds:
        return ()

    slot_bindings: dict = {}
    infl_bindings: dict = {}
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
    if slot_bindings or infl_bindings:
        _preview._populate_msa_owner_entry(source, owner_entry)

    # Only emit kinds that are active for this scope.
    all_links = links_from_bindings(slot_bindings, infl_bindings, owner_entry)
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


def _wire_plan(bindings_attr: str, bindings: dict, remap: dict, owners: dict):
    """Minimal plan stand-in for the categories wire helpers."""
    from types import SimpleNamespace
    return SimpleNamespace(
        **{
            bindings_attr: bindings,
            "msa_slot_bindings": bindings if bindings_attr == "msa_slot_bindings"
            else {},
            "msa_infl_feat_bindings": bindings if bindings_attr == "msa_infl_feat_bindings"
            else {},
            "identity_remap": remap,
            "msa_owner_entry": owners,
        }
    )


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
