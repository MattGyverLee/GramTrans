"""Deferred Links — plan-time decisions applied once after the leaf walk.

Issue #282 / #290. Glossary term: **Deferred Link**.

Hybrid public surface (design-it-twice on #282):

Default path (Preview → Move)
-----------------------------
- ``plan(source, target, scope)`` → ordered ``tuple[DeferredLink, ...]``
- ``apply(links, target)`` → ``DeferredLinkResult``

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
- ``apply_only(links, target, kinds)`` — apply a subset of kinds

Schedule
--------
``SCHEDULE`` is the fixed, live ordered tuple of ``DeferredLinkKind``. It is
empty in this scaffold (#290): no Preview/Move behaviour change yet; the
legacy ``_ensure_*`` ladder is untouched. Later tickets (#291–#294) add kinds
to ``SCHEDULE`` and migrate producers/consumers one pass at a time.

Apply rules (once kinds are live; stubs below obey them vacuously)
-----------------------------------------------------------------
- Plan record is authoritative for *what* to wire; live Target GUID lookup
  may obtain objects; no re-decide / source re-walk.
- Partial failure continues the schedule; failures are first-class
  ``DeferredLinkFailure`` records on ``RunReport``.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Sequence, Tuple


# ============================================================================
# Types
# ============================================================================

class DeferredLinkKind(enum.Enum):
    """Deferred Link kinds in fixed ladder order (#282).

    Declaration order IS the intended schedule (today's proven post-leaf
    ladder). A kind is LIVE only when it also appears in ``SCHEDULE`` —
    empty until #291+ migrates passes onto this module.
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


#: Live ordered schedule. Empty until kinds migrate (#291+). ``plan`` /
#: ``apply`` walk this tuple only — enum members not listed here stay inert.
SCHEDULE: Tuple[DeferredLinkKind, ...] = ()


@dataclass(frozen=True)
class DeferredLinkScope:
    """Bounds what ``plan`` gathers.

    ``kinds`` empty means "every kind in ``SCHEDULE``". Scaffold: unused
    beyond the type surface — ``plan`` returns ``()`` while ``SCHEDULE``
    is empty.
    """
    kinds: tuple = ()  # tuple[DeferredLinkKind, ...]


@dataclass(frozen=True)
class DeferredLink:
    """One planned Deferred Link decision (Preview → ``RunPlan.deferred_links``).

    ``owner_guid`` is the source-side owner whose target counterpart receives
    the link. ``endpoint_guids`` are the source-side far endpoints. ``attr``
    disambiguates owners that carry more than one linkable field (e.g. feature
    structures keyed ``"<guid>|<attr>"``). ``label`` is Preview narration.
    """
    kind: DeferredLinkKind
    owner_guid: str
    endpoint_guids: tuple = ()
    label: str = ""
    attr: str = ""

    def __post_init__(self) -> None:
        if not self.owner_guid:
            raise ValueError("DeferredLink.owner_guid must be non-empty")
        if not isinstance(self.kind, DeferredLinkKind):
            raise TypeError(
                f"DeferredLink.kind must be DeferredLinkKind, got {type(self.kind)!r}"
            )

    def to_dict(self) -> dict:
        """JSON-friendly snapshot row (omit-empty siblings stay empty strings)."""
        return {
            "kind": self.kind.value,
            "owner_guid": self.owner_guid,
            "endpoint_guids": list(self.endpoint_guids),
            "label": self.label,
            "attr": self.attr,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DeferredLink":
        return cls(
            kind=DeferredLinkKind(data["kind"]),
            owner_guid=data["owner_guid"],
            endpoint_guids=tuple(data.get("endpoint_guids") or ()),
            label=data.get("label", "") or "",
            attr=data.get("attr", "") or "",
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
    Scaffold apply returns the empty default.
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
# Default path (stubs — no behaviour until SCHEDULE grows)
# ============================================================================

def plan(source: Any, target: Any,
         scope: Optional[DeferredLinkScope] = None) -> tuple:
    """Gather Deferred Link decisions for Preview.

    Scaffold (#290): ``SCHEDULE`` is empty, so this always returns ``()``.
    No source walk, no stash, no dual-fire change.
    """
    del source, target, scope  # unused while SCHEDULE is empty
    if not SCHEDULE:
        return ()
    # Future: walk SCHEDULE (optionally filtered by scope.kinds) and emit
    # DeferredLink records. Unreachable while SCHEDULE is empty.
    return ()


def apply(links: Sequence[DeferredLink], target: Any) -> DeferredLinkResult:
    """Apply planned Deferred Links once after the leaf walk (Move).

    Scaffold (#290): no-op — returns an empty ``DeferredLinkResult``. Does
    not touch the target. Legacy ``_ensure_*`` paths remain authoritative.
    """
    del links, target
    return DeferredLinkResult()


# ============================================================================
# Power helpers (tests / migration)
# ============================================================================

def preview_lines(links: Sequence[DeferredLink]) -> list:
    """Preview extra-lines section for Deferred Links.

    Power helper — not the default Preview path until a later ticket wires
    it into ``render_preview_extra_lines``. Scaffold: empty list when there
    are no links; otherwise one line per link (stable, deterministic).
    """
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
               kinds: Iterable[DeferredLinkKind]) -> DeferredLinkResult:
    """Apply only the named kinds (tests / migration).

    Power helper. Scaffold: filters then delegates to ``apply``, which is
    still a no-op while no writers exist.
    """
    wanted = frozenset(kinds)
    subset = tuple(link for link in links if link.kind in wanted)
    return apply(subset, target)


# ============================================================================
# Snapshot helpers (RunPlan / RunReport JSON)
# ============================================================================

def links_to_snapshot(links: Sequence[DeferredLink]) -> list:
    """Serialize an ordered deferred-link tuple for snapshot JSON."""
    return [link.to_dict() for link in links]


def links_from_snapshot(rows: Sequence[dict]) -> tuple:
    """Deserialize snapshot rows back to an ordered ``DeferredLink`` tuple."""
    return tuple(DeferredLink.from_dict(row) for row in rows)
