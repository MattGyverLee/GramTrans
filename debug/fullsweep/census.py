"""Feature 035 -- Group E, plane 2: THE GENERIC PER-OBJECT FIELD CENSUS
(T037 of specs/035-fullsweep-fidelity/tasks.md Phase 5 / US2; reworked by T045i).

This is the *field*-level accounting plane. Plane 1 (object presence/absence,
``compare.py``) answers "is this source object in the target at all". Plane 2
answers "and is every field on it faithful". FR-093 keeps the two planes
separate; nothing here reports object presence.

The governing constraint is FR-051: the census ranges over **every field
obtainable from an in-scope object's own class**, never a hand-listed set of
fields chosen per class. A hand-list cannot grow when the model grows, so it
silently stops measuring; an enumeration can, and MUST report the growth.

THE FIELD SET (research.md D-02a, ratified 2026-09-24, implemented T045i). The
census reads every stored, non-virtual model field of the class -- what the LCM
metadata cache says the class HAS -- through ``field_reader.FieldReader``. It no
longer consults the transfer engine's ``GetSyncableProperties`` surface at all:
that surface is what the engine already CLAIMS to carry, so subtracting it
hid exactly the fields the engine silently fails to carry (FR-066's old
``engine_omitted`` set). The effective exclusion for a class is now exactly

    roster entries for that class   (contracts/expected-divergent.json)

and so

    compared = model_fields - roster_excluded.

Two refusals keep that honest. A roster entry that names a field the class does
not have RAISES (it would otherwise be an exclusion that excludes nothing and
looks like one). An object whose key set differs from the class field set
RAISES: the reader returns every field for every object (an absent value is
``None``/empty, never a missing key), so a difference is a reader bug and must
reach the caller as a harness error, not as a sparse object.

WHAT IS PUBLISHED INSTEAD OF ``engine_omitted``. Per field, per class: whether
the field was LOST this run, and whether an engine-gap ledger entry covers it.
The ledger (T045g, ``contracts/engine-gap-ledger.json``) ships EMPTY (unseeded).
While no ledger entry is consulted the ledger-covered half is the string
``"unseeded"`` -- NEVER 0 and never an empty list, because "no ledger" read as
"no covered gaps" is the silence this feature exists to remove
(cycle7-domain.md R7). Once the comparator holds a ledger with entries,
``lost_by_field`` is STILL the full, unfiltered lost set; the subset a ledger
could excuse is published alongside it as ``lost_ledger_eligible_by_field``. ``omitted_growth`` is reused on
both halves: growth of the lost set between runs is reduced fidelity and is
reported, not absorbed.

LCM ACCESS IS INJECTED. ``census_fields`` takes a ``field_source`` callable, the
same pattern ``moves.run_double_move`` uses for ``census``: the live
implementation (``field_reader.FieldReader.field_source``) reaches the database,
and a test supplies a fake. Nothing in this module imports LCM.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_ROSTER_PATH = (
    _ROOT / "specs" / "035-fullsweep-fidelity" / "contracts" / "expected-divergent.json"
)

#: FR-063 -- the tool appends this line to a Carrier-B ``Description`` on every
#: run. The prose around it is still compared; the tag segment itself is never
#: reported as a mismatch.
DEFAULT_TAG_LINE_MARKER = "[GT-Tag]: "


class CensusContractError(RuntimeError):
    """The census could not be constructed as specified -- a malformed roster,
    or a field source that cannot enumerate a class's fields at all. Distinct
    from an ordinary fidelity failure: this means the MEASUREMENT is broken, so
    it must reach the caller as a harness error rather than a clean pass
    (FR-051: an unenumerable class is not an empty one)."""


# ===========================================================================
# THE EXPECTED_DIVERGENT ROSTER (T038's artifact, loaded here)
# ===========================================================================

@dataclass(frozen=True)
class ExpectedDivergentRoster:
    """contracts/expected-divergent.json, parsed. FR-052/FR-053/FR-066."""

    schema_version: int
    excluded: Mapping[str, frozenset]
    compared_not_excluded: Mapping[str, frozenset]
    tag_line_marker: str
    carrier_a_fields: frozenset
    carrier_b_fields: frozenset
    source_path: str

    def excluded_for(self, cls: str) -> frozenset:
        """The roster's entries for a class. Since T045i this IS the effective
        exclusion: ``compared = model - excluded_for(cls)``; the engine's
        syncable surface no longer subtracts anything."""
        return self.excluded.get(cls, frozenset())

    def is_roster_excluded(self, cls: str, field: str) -> bool:
        return field in self.excluded_for(cls)


def load_expected_divergent(path: Optional[Path] = None) -> ExpectedDivergentRoster:
    """Load and validate the roster. Raises rather than degrading: a comparator
    running without its exclusion roster would report every excluded field as
    loss, which is worse than not running (FR-052 permits no other exclusion
    mechanism, so an absent roster is not "no exclusions")."""
    p = Path(path) if path is not None else DEFAULT_ROSTER_PATH
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CensusContractError(
            "[FR-052] the EXPECTED_DIVERGENT roster is REQUIRED and was not "
            "found at %r; refusing to run a field census with no exclusion "
            "roster (every excluded field would be reported as loss)" % (str(p),)
        ) from exc
    except (ValueError, OSError) as exc:
        raise CensusContractError(
            "[FR-052] the EXPECTED_DIVERGENT roster at %r is unreadable: %s"
            % (str(p), exc)
        ) from exc

    if not isinstance(raw, dict):
        raise CensusContractError("[FR-052] roster root must be an object")
    if raw.get("schema_version") != 1:
        raise CensusContractError(
            "[FR-052] roster schema_version must be 1, got %r"
            % (raw.get("schema_version"),)
        )

    excluded: dict = {}
    for i, e in enumerate(raw.get("entries") or []):
        if not isinstance(e, dict):
            raise CensusContractError("[FR-052] roster entry %d is not an object" % i)
        for key in ("class", "field", "rationale"):
            if not e.get(key):
                raise CensusContractError(
                    "[FR-052] roster entry %d is missing a non-empty %r; every "
                    "exclusion MUST carry its rationale, because promoting a "
                    "field onto this roster is a recorded, reviewable act "
                    "(FR-056)" % (i, key)
                )
        excluded.setdefault(e["class"], set()).add(e["field"])

    compared: dict = {}
    for e in raw.get("compared_not_excluded") or []:
        if isinstance(e, dict) and e.get("class") and e.get("field"):
            compared.setdefault(e["class"], set()).add(e["field"])

    # A field cannot be both excluded and explicitly compared -- that would make
    # the roster self-contradictory and the verdict depend on lookup order.
    for cls, fields in compared.items():
        clash = fields & excluded.get(cls, set())
        if clash:
            raise CensusContractError(
                "[FR-052] roster is self-contradictory for class %r: %s appear "
                "in BOTH entries (excluded) and compared_not_excluded"
                % (cls, ", ".join(sorted(clash)))
            )

    strip = raw.get("tag_stripping") or {}
    marker = ((strip.get("carrier_b") or {}).get("line_marker")
              or DEFAULT_TAG_LINE_MARKER)
    return ExpectedDivergentRoster(
        schema_version=1,
        excluded={k: frozenset(v) for k, v in excluded.items()},
        compared_not_excluded={k: frozenset(v) for k, v in compared.items()},
        tag_line_marker=marker,
        carrier_a_fields=frozenset((strip.get("carrier_a") or {}).get("fields") or ()),
        carrier_b_fields=frozenset((strip.get("carrier_b") or {}).get("fields") or ()),
        source_path=str(p),
    )


def strip_provenance_tag(value, roster: ExpectedDivergentRoster):
    """FR-063: remove the tool's own appended tag segment so the SURROUNDING
    prose can be compared, and so the tag itself is never reported as a
    mismatch. Only whole marker-led lines are removed; a line that merely
    mentions the marker mid-sentence is prose and is kept.

    A multistring (``{language-tag: text}``, which is what a Carrier-B
    ``Description`` is under the class-agnostic reader) is stripped per
    alternative. An alternative that is nothing BUT the tag becomes empty and is
    dropped, matching how the reader treats an empty alternative as absent.
    Anything else passes through untouched -- this is a text rule, not a
    coercion.
    """
    if isinstance(value, Mapping):
        out = {}
        for k, v in value.items():
            stripped = strip_provenance_tag(v, roster)
            if stripped:
                out[k] = stripped
        return out
    if not isinstance(value, str):
        return value
    marker = roster.tag_line_marker
    lines = value.splitlines()
    kept = [ln for ln in lines if not ln.lstrip().startswith(marker)]
    if len(kept) == len(lines):
        return value
    return "\n".join(kept).strip()


# ===========================================================================
# PER-CLASS COVERAGE: what could be measured vs what the roster excludes
# ===========================================================================

@dataclass(frozen=True)
class ClassFieldCoverage:
    """One class's field accounting, as it appears on every artifact (FR-052).

    ``model_fields`` is everything the class stores; ``roster_excluded`` is what
    the roster removes, each with a recorded rationale; ``compared`` is the
    difference. There is no third set: nothing is excluded for being
    "unsupported by the engine" any more (see the module docstring).
    ``field_types`` maps field name -> CellarPropertyType name, and is what the
    comparison layer chooses its rule from. ``custom_fields`` are keyed by
    NAME, never flid (flids differ per project).
    """

    cls: str
    model_fields: tuple
    roster_excluded: tuple
    compared: tuple
    field_types: Mapping = field(default_factory=dict)
    custom_fields: tuple = ()

    def as_dict(self) -> dict:
        return {
            "model_field_count": len(self.model_fields),
            "roster_excluded": list(self.roster_excluded),
            "compared": list(self.compared),
            "custom_fields": list(self.custom_fields),
        }


def class_field_coverage(
    cls: str,
    model_fields: Iterable[str],
    roster: ExpectedDivergentRoster,
    *,
    field_types: Optional[Mapping] = None,
    custom_fields: Iterable[str] = (),
) -> ClassFieldCoverage:
    """FR-051/FR-052. ``compared = model - roster_excluded``.

    Two refusals, both harness errors rather than measurements:

    * an EMPTY ``model_fields``: the field source could not enumerate the
      class, and proceeding would report full coverage over nothing;
    * a roster entry for this class that names a field the class does NOT have:
      an exclusion that excludes nothing, which reads as a deliberate decision
      and is in fact a typo or a stale row (the model changed under it).
    """
    model = frozenset(model_fields)
    if not model:
        raise CensusContractError(
            "[FR-051] no model fields could be enumerated for class %r; the "
            "census refuses to report coverage it did not measure" % (cls,)
        )
    excluded = roster.excluded_for(cls)
    stray = excluded - model
    if stray:
        raise CensusContractError(
            "[FR-052] the EXPECTED_DIVERGENT roster excludes %s for class %r, "
            "but %r has no such field (%d model fields enumerated). An "
            "exclusion naming a non-model field excludes nothing and would "
            "pass for a deliberate decision; correct or remove the entry"
            % (", ".join(sorted(stray)), cls, cls, len(model))
        )
    return ClassFieldCoverage(
        cls=cls,
        model_fields=tuple(sorted(model)),
        roster_excluded=tuple(sorted(excluded)),
        compared=tuple(sorted(model - excluded)),
        field_types=dict(field_types or {}),
        custom_fields=tuple(sorted(frozenset(custom_fields))),
    )


# ===========================================================================
# THE CENSUS ITSELF
# ===========================================================================

@dataclass
class FieldCensus:
    """Per-class, per-object field values plus the per-class coverage block that
    FR-052 requires on every artifact."""

    values: dict           # class -> guid -> {field: value}
    coverage: dict         # class -> ClassFieldCoverage

    def excluded_by_class(self) -> dict:
        """The artifact's enumerated roster exclusions (FR-052)."""
        return {c: list(cov.roster_excluded) for c, cov in sorted(self.coverage.items())}

    def as_dict(self) -> dict:
        return {
            "classes_measured": sorted(self.coverage),
            "object_count": sum(len(v) for v in self.values.values()),
            "coverage": {c: cov.as_dict() for c, cov in sorted(self.coverage.items())},
            "roster_excluded_by_class": self.excluded_by_class(),
        }


def census_fields(
    objects_by_class: Mapping[str, Iterable[str]],
    *,
    field_source: Callable[[str, str], tuple],
    roster: ExpectedDivergentRoster,
    schema_source: Optional[Callable[[str], object]] = None,
) -> FieldCensus:
    """Walk every in-scope object and record every COMPARED field's value.

    ``field_source(cls, guid)`` returns ``(model_fields, values)``: the class's
    full stored-field set and ``{field: value}`` for this object. The key set
    of ``values`` MUST equal ``model_fields`` exactly -- the reader supplies
    every field for every object, an absent value being ``None``/empty -- and a
    difference raises ``CensusContractError`` naming the missing and extra keys.
    (This replaces the T045a(c) "union of whatever each object exposed" rule,
    which existed only because ``GetSyncableProperties`` emits a key on
    presence; the model-field reader has no such sparseness.)

    ``model_fields`` must also agree across the objects of one class.

    ``schema_source(cls)`` is optional and supplies ``field_types()`` (name ->
    CellarPropertyType name) and ``custom_fields()`` for the coverage block.

    FR-063 tag-stripping is applied to Carrier-B fields as values are recorded,
    so downstream comparison never sees the tool's own tag.
    """
    values: dict = {}
    coverage: dict = {}
    for cls in sorted(objects_by_class):
        guids = list(objects_by_class[cls] or ())
        if not guids:
            continue
        raw: dict = {}
        model: Optional[frozenset] = None
        for guid in guids:
            model_fields, props = field_source(cls, guid)
            if not isinstance(props, Mapping):
                raise CensusContractError(
                    "[FR-051] field source for %s/%s returned a non-mapping "
                    "value (%r)" % (cls, guid, type(props).__name__)
                )
            this_model = frozenset(model_fields or ())
            if model is None:
                model = this_model
            elif this_model != model:
                raise CensusContractError(
                    "[FR-051] field source disagrees with itself about the "
                    "field set of class %r (object %s): %s" % (
                        cls, guid, ", ".join(sorted(this_model ^ model)))
                )
            keys = frozenset(props.keys())
            if keys != model:
                raise CensusContractError(
                    "[FR-051] object %s/%s returned a key set that differs from "
                    "the class field set -- missing: %s; extra: %s. The reader "
                    "returns EVERY field for EVERY object, so this is a reader "
                    "bug, not a sparse object"
                    % (cls, guid, sorted(model - keys) or "none",
                       sorted(keys - model) or "none")
                )
            raw[guid] = dict(props)
        schema = schema_source(cls) if schema_source is not None else None
        cov = class_field_coverage(
            cls, model, roster,
            field_types=(schema.field_types() if schema is not None else None),
            custom_fields=(schema.custom_fields() if schema is not None else ()),
        )
        coverage[cls] = cov
        compared = cov.compared
        values[cls] = {
            guid: {
                f: (strip_provenance_tag(props[f], roster)
                    if f in roster.carrier_b_fields else props[f])
                for f in compared
            }
            for guid, props in raw.items()
        }
    return FieldCensus(values=values, coverage=coverage)


# ===========================================================================
# COVERAGE REGRESSION: growth of the omitted set (FR-052 / FR-066)
# ===========================================================================

def omitted_growth(previous: Mapping[str, Iterable[str]],
                   current: Mapping[str, Iterable[str]]) -> dict:
    """FR-052/FR-066: any GROWTH of a per-class field set between runs is
    reduced coverage (or, for the lost-field set, reduced fidelity) and MUST be
    reported, never silently absorbed. Used on BOTH halves of
    ``field_loss_block`` -- the lost set and the ledger-covered set.

    Shrinkage is not a failure -- the engine started carrying something it used
    to lose -- but it is recorded, because a reader comparing two artifacts
    should not have to diff them by hand.

    A class present now and absent before is NOT growth: it was never measured,
    so there is no baseline to have regressed against. It is reported under
    ``classes_new`` so the distinction stays visible.
    """
    prev = {c: frozenset(f or ()) for c, f in (previous or {}).items()}
    cur = {c: frozenset(f or ()) for c, f in (current or {}).items()}
    grew: dict = {}
    shrank: dict = {}
    for cls in sorted(set(prev) & set(cur)):
        added = cur[cls] - prev[cls]
        removed = prev[cls] - cur[cls]
        if added:
            grew[cls] = sorted(added)
        if removed:
            shrank[cls] = sorted(removed)
    return {
        "coverage_reduced": bool(grew),
        "grew": grew,
        "shrank": shrank,
        "classes_new": sorted(set(cur) - set(prev)),
        "classes_absent_now": sorted(set(prev) - set(cur)),
    }


# ===========================================================================
# THE PER-FIELD LOSS BLOCK (replaces engine_omitted on the artifact)
# ===========================================================================

#: The ledger-covered half's value while ``contracts/engine-gap-ledger.json``
#: (T045g) does not exist. A STRING, deliberately: 0, ``{}`` or ``[]`` would read
#: as "the ledger covers nothing", which is a measurement; "unseeded" says no
#: ledger was consulted at all (cycle7-domain.md R7).
LEDGER_UNSEEDED = "unseeded"


def lost_fields_by_class(field_counters: Mapping[str, Mapping], *,
                         eligible: Optional[Mapping[str, Iterable[str]]] = None) -> dict:
    """``{class: [field, ...]}`` for every field with at least one finding this
    run. ``field_counters`` is ``{class: {field: {"performed", "findings",
    "refused"}}}`` -- the comparator's per-class ``fields`` block. A field that
    was compared and clean, or refused, is NOT lost; refusals are published
    separately by the comparator, never folded into either number.

    ``eligible`` (T045g): when given, restricts the result to fields with at
    least one ledger-ELIGIBLE finding (``ledger.is_ledger_eligible``); ``None``
    (the default) is unfiltered. ``field_loss_block`` uses this ONLY for the
    separate ``lost_ledger_eligible_by_field`` key. ``lost_by_field`` is never
    filtered: an order, writing-system or wrong-value loss is a loss whether or
    not a ledger exists (R7)."""
    out: dict = {}
    for cls, fields in sorted((field_counters or {}).items()):
        names = sorted(f for f, row in fields.items() if (row or {}).get("findings"))
        if eligible is not None:
            allowed = set(eligible.get(cls, ()))
            names = [f for f in names if f in allowed]
        if names:
            out[cls] = names
    return out


def field_loss_block(
    field_counters: Optional[Mapping[str, Mapping]],
    *,
    ledger_covered: Optional[Mapping[str, Iterable[str]]] = None,
    previous_lost: Optional[Mapping[str, Iterable[str]]] = None,
    previous_ledger_covered: Optional[Mapping[str, Iterable[str]]] = None,
    eligible: Optional[Mapping[str, Iterable[str]]] = None,
) -> dict:
    """The artifact's per-field lost / ledger-covered block.

    ``field_counters`` None means the field plane was NOT measured: the block
    says so (``"not measured"``) rather than reporting an empty lost set.

    ``ledger_covered`` None means no ledger exists to consult -> the string
    ``LEDGER_UNSEEDED``, and its growth is likewise ``LEDGER_UNSEEDED``
    (growth of nothing is not "no growth"). Pass a mapping once T045g seeds one.
    """
    if field_counters is None:
        return {"lost_by_field": "not measured",
                "ledger_covered_by_field": LEDGER_UNSEEDED,
                "lost_growth_since_previous_run": "not measured",
                "ledger_growth_since_previous_run": LEDGER_UNSEEDED}
    # R7: ``lost_by_field`` is NEVER filtered by ledger eligibility.
    lost = lost_fields_by_class(field_counters)
    block = {"lost_by_field": lost}
    if eligible is not None:
        block["lost_ledger_eligible_by_field"] = lost_fields_by_class(
            field_counters, eligible=eligible)
    if ledger_covered is None:
        block["ledger_covered_by_field"] = LEDGER_UNSEEDED
        block["ledger_growth_since_previous_run"] = LEDGER_UNSEEDED
    else:
        covered = {c: sorted(f) for c, f in ledger_covered.items()}
        block["ledger_covered_by_field"] = covered
        block["ledger_growth_since_previous_run"] = omitted_growth(
            previous_ledger_covered or {}, covered)
    block["lost_growth_since_previous_run"] = omitted_growth(
        previous_lost or {}, lost)
    return block
