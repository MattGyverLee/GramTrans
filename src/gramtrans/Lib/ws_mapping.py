"""Writing-system mapping validation (T036, spec.md FR-011 / Clarification Q3).

Pure-Python validation: given a set of source WS IDs (with kind) that the
current Selection requires, and a user-supplied `WSMapping`, decide whether
the mapping is complete and 1:1.

Mapping materialization into the target (creating WSs flagged
`create_in_target=True`) is implemented at runtime by
`Lib/api.py`'s `_ensure_writing_systems` pre-pass (invoked from `execute_move`
before `transfer.execute`, alongside the custom-field schema pre-pass); this
module is the read-only validator and stays import-safe without flexicon /
pythonnet.
"""
from __future__ import annotations

import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import FrozenSet, Iterable, Optional, Set, Tuple

if __package__:
    from .models import (
        DROP_ORIGIN_WS_USAGE, DroppedItemRecord, SkipReason, WSChoice, WSKind,
        WSMapping,
    )
else:
    from models import (
        DROP_ORIGIN_WS_USAGE, DroppedItemRecord, SkipReason, WSChoice, WSKind,
        WSMapping,
    )

_log = logging.getLogger(__name__)


# ============================================================================
# Exceptions
# ============================================================================

class WSMappingError(Exception):
    """Base class for WS-mapping errors surfaced by `validate`."""


class WSMappingIncomplete(WSMappingError):
    """Raised when the user-provided WSMapping doesn't cover every required
    source writing system. The missing set is exposed via the `.missing`
    attribute as a frozenset of (source_ws_id, WSKind) pairs."""

    def __init__(self, missing: FrozenSet[Tuple[str, WSKind]]) -> None:
        self.missing = missing
        formatted = ", ".join(
            f"{ws_id!r} ({kind.value})" for ws_id, kind in sorted(missing, key=lambda x: x[0])
        )
        super().__init__(f"WS mapping incomplete: missing {formatted}")


class WSMappingOverspecified(WSMappingError):
    """Raised when the user-provided WSMapping carries entries for WSs that
    the current Selection doesn't reference. Not a hard error in production
    (the extras are simply ignored), but tests use it to verify the WSs the
    user is asked to map are exactly the ones actually needed."""

    def __init__(self, extras: FrozenSet[Tuple[str, WSKind]]) -> None:
        self.extras = extras
        super().__init__(f"WS mapping overspecified: extras {sorted(extras)}")


# ============================================================================
# Public API
# ============================================================================

def required_ws_set(pairs: Iterable[Tuple[str, WSKind]]) -> FrozenSet[Tuple[str, WSKind]]:
    """Build a frozenset of (source_ws_id, kind) pairs from an arbitrary
    iterable. Caller is the closure walker — it asks each selected piece for
    its `required_writing_systems()` and feeds the union here.
    """
    return frozenset(pairs)


#: Mapped target Id for a source writing system the operator skipped on the
# Writing Systems page. flexicon drops values whose mapped Id is absent from
# the target -- unlike an unmapped Id, which would write by identity (#324).
_SKIPPED_WS_TARGET_ID = "__gramtrans:skipped-writing-system__"


def operator_skipped_ws_tags(ws_choices=()) -> frozenset:
    """Source writing-system Ids the user chose to SKIP in the WS wizard."""
    out = set()
    for c in ws_choices or ():
        choice = getattr(c, "choice", c)
        if getattr(choice, "value", choice) == WSChoice.SKIP.value:
            out.add(c.source_ws_id)
    return frozenset(out)


def to_ws_map_dict(ws_mapping, ws_choices=()) -> dict:
    """Flatten a `WSMapping` into the ``{source_ws_id: target_ws_id}`` dict that
    flexicon's ``BaseOperations.ApplySyncableProperties(item, props, ws_map=...)``
    expects.

    ApplySyncableProperties applies each multilingual value under the target WS
    whose Id equals the *mapped* source Id (identity when no mapping), and
    SILENTLY SKIPS any value whose mapped target WS Id is absent from the target
    project. So a source vernacular Id (e.g. ``mgz``) that has no counterpart in
    the target is dropped and the field lands empty — unless a mapping entry
    routes it to a target WS that exists (e.g. ``mgz`` -> ``etu``). This helper
    produces that dict once so the execute layer can pass it to every
    ApplySyncableProperties call.

    Per FR-211 / issue #324, each operator SKIP choice is also mapped to
    ``_SKIPPED_WS_TARGET_ID`` so flexicon does not write that tag by identity
    when the target already has a writing system with the same Id.

    Returns ``{}`` for a None / empty mapping (identity behavior downstream).
    """
    if ws_mapping is None:
        out: dict = {}
    else:
        entries = getattr(ws_mapping, "entries", None) or ()
        out = {e.source_ws_id: e.target_ws_id for e in entries if e.target_ws_id}
    for tag in operator_skipped_ws_tags(ws_choices):
        out.setdefault(tag, _SKIPPED_WS_TARGET_ID)
    return out


def validate(ws_mapping: WSMapping,
             required: FrozenSet[Tuple[str, WSKind]],
             *, strict_overspec: bool = False) -> None:
    """Verify that `ws_mapping` covers every (source_ws_id, kind) pair in
    `required`. Raises `WSMappingIncomplete` listing the missing entries
    otherwise.

    If `strict_overspec=True`, also raise `WSMappingOverspecified` when the
    mapping carries entries the Selection doesn't reference. Default is
    permissive — production runs ignore extras (the user may have mapped
    extra WSs in anticipation of future selections).
    """
    provided = frozenset(
        (e.source_ws_id, e.source_ws_kind) for e in ws_mapping.entries
    )
    missing = required - provided
    if missing:
        raise WSMappingIncomplete(missing)
    if strict_overspec:
        extras = provided - required
        if extras:
            raise WSMappingOverspecified(extras)


def is_complete(ws_mapping: WSMapping,
                required: FrozenSet[Tuple[str, WSKind]]) -> bool:
    """Predicate form of `validate` — True iff `ws_mapping` covers every
    required pair. Use this in UI gating (Move button stays disabled until
    the WS mapping is complete)."""
    try:
        validate(ws_mapping, required, strict_overspec=False)
        return True
    except WSMappingIncomplete:
        return False


# ============================================================================
# Phase 2 (US2 / FR-209..212) -- writing-system mismatch wizard support
# ============================================================================

from typing import Protocol

if __package__:
    from .models import WSMismatch
else:
    from models import WSMismatch


class WSResolver(Protocol):
    """Phase 2 -- the interactive WS wizard's contract.

    Production: PyQt `Lib/ui/ws_wizard.py.WSWizard` (deferred).
    Tests: FakeWSResolver in tests/unit/conftest.py.
    """

    def resolve(self, mismatches):
        """Block until the user has resolved every mismatch.

        Args:
            mismatches: tuple[WSMismatch, ...].

        Returns:
            tuple[WSMappingChoice, ...] of the same length and order.

        Raises:
            UserCancelled: if the user dismisses the wizard.
        """
        ...


def _enumerate_ws(project):
    """Return tuple of WS descriptor dicts {id, kind, handle} for a
    flexicon project.  Tolerates several accessor shapes; uses
    WritingSystems.GetAll() per the flexicon API."""
    if project is None:
        return ()
    out = []
    ws_ops = getattr(project, "WritingSystems", None)
    if ws_ops is None:
        return ()
    try:
        ws_defs = list(ws_ops.GetAll())
    except (AttributeError, TypeError):
        return ()
    # WS kind classification. The live WS descriptor
    # (CoreWritingSystemDefinition) exposes NO ``IsVernacular`` attribute, so the
    # legacy per-descriptor probe silently defaulted EVERY WS to VERNACULAR
    # (live-confirmed: analysis WS like ``en``/``es`` were mis-tagged vernacular,
    # corrupting primary-vernacular detection and the related-language defaults).
    # Prefer the project's own vernacular membership
    # (``WritingSystems.GetVernacular()``); a WS in that set is VERNACULAR,
    # everything else ANALYSIS (dual-role WSs resolve to VERNACULAR, the correct
    # precedence for primary-vernacular logic). Fall back to the legacy
    # ``IsVernacular`` probe only when GetVernacular is unavailable/empty -- the
    # host-free unit-test fakes expose IsVernacular but not GetVernacular.
    vern_ids = None
    getv = getattr(ws_ops, "GetVernacular", None)
    if callable(getv):
        try:
            vern_ids = {
                str(getattr(w, "Id", None) or getattr(w, "id", ""))
                for w in getv()
            }
            vern_ids.discard("")
        except (AttributeError, TypeError):
            vern_ids = None
    for wd in ws_defs:
        try:
            ws_id = wd.Id
        except AttributeError:
            ws_id = getattr(wd, "id", None) or ""
        try:
            handle = wd.Handle
        except AttributeError:
            handle = getattr(wd, "handle", None)
        if vern_ids:  # authoritative membership from the project
            kind = WSKind.VERNACULAR if str(ws_id) in vern_ids else WSKind.ANALYSIS
        else:
            # Legacy fallback (test fakes / no GetVernacular): probe IsVernacular,
            # default VERNACULAR when even that attribute is absent.
            kind = WSKind.VERNACULAR
            try:
                if not wd.IsVernacular:
                    kind = WSKind.ANALYSIS
            except AttributeError:
                pass
        if ws_id:
            out.append({"id": str(ws_id), "kind": kind, "handle": handle})
    return tuple(out)


def _similarity_rank(source_id: str, candidate_id: str) -> int:
    """Lower rank = better match. Used to sort target_ws_candidates so
    the most likely "did you mean" appears first in the wizard.

    Ranks:
        0: exact (won't show in mismatches but kept for symmetry)
        1: same primary language tag prefix (ko-* vs ko-*)
        2: same first-3 chars (koh-x-Latn ~ koh-Hang)
        3: any other target WS
    """
    if source_id == candidate_id:
        return 0
    s_lang = source_id.split("-", 1)[0]
    c_lang = candidate_id.split("-", 1)[0]
    if s_lang == c_lang:
        return 1
    # Same first 2 chars (ko vs koh, etc.) -- close-enough match.
    if len(s_lang) >= 2 and len(c_lang) >= 2 and s_lang[:2] == c_lang[:2]:
        return 2
    return 3


def detect_ws_mismatches(source, target):
    """T031 / FR-209 -- enumerate every source WS whose Id is NOT in the
    target project's WS list, returning similarity-sorted candidates.

    Args:
        source: flexicon FLExProject (read-only).
        target: flexicon FLExProject (read-only here).

    Returns:
        tuple[WSMismatch, ...] sorted by source_ws_id.  Empty when
        every source WS is already in the target.
    """
    src_ws = _enumerate_ws(source)
    tgt_ws = _enumerate_ws(target)
    tgt_ids = {w["id"] for w in tgt_ws}
    tgt_id_list = [w["id"] for w in tgt_ws]
    out = []
    for sw in src_ws:
        if sw["id"] in tgt_ids:
            continue
        candidates = sorted(
            tgt_id_list, key=lambda c: (_similarity_rank(sw["id"], c), c)
        )
        out.append(WSMismatch(
            source_ws_id=sw["id"],
            source_ws_kind=sw["kind"],
            target_ws_candidates=tuple(candidates),
        ))
    out.sort(key=lambda m: m.source_ws_id)
    return tuple(out)


# ============================================================================
# Feature 032 US4 (FR-012..FR-015) -- related-languages default correspondence
# ============================================================================

def _primary_vernacular(ws_descriptors):
    """Return the descriptor of the primary vernacular WS, or None.

    The primary vernacular is the map anchor (contracts/ws-mapping-default.md):
    the vernacular WS whose Id is the bare base language subtag (no extension,
    e.g. ``eja`` rather than ``eja-fonipa``).  When no vernacular WS is bare,
    fall back to the shortest-Id vernacular (deterministic tie-break by Id).
    Returns None when the side has no vernacular WS at all (FR-015: target
    with no primary vernacular leaves the primary row unresolved).
    """
    vern = [w for w in ws_descriptors if w["kind"] == WSKind.VERNACULAR]
    if not vern:
        return None
    for w in vern:
        if "-" not in w["id"]:
            return w
    return min(vern, key=lambda w: (len(w["id"]), w["id"]))


def _subtag_suffix(ws_id: str, primary_base: str) -> str:
    """Subtag suffix of ``ws_id`` relative to ``primary_base`` (FR-013).

    ``eja-fonipa`` relative to primary base ``eja`` -> ``-fonipa``;
    ``eja`` relative to ``eja`` -> ```` (the primary itself).  When ``ws_id``
    does not extend ``primary_base`` (a differing base language on the same
    side), the suffix is everything after this Id's own base subtag, so that
    ``def-fonipa`` still yields ``-fonipa`` -- which is what lets an ambiguous
    (>1 target sub sharing a suffix) case be detected and left unresolved.
    """
    if ws_id == primary_base:
        return ""
    if ws_id.startswith(primary_base + "-"):
        return ws_id[len(primary_base):]
    parts = ws_id.split("-", 1)
    return "-" + parts[1] if len(parts) > 1 else ""


def default_ws_choices(source, target):
    """FR-012..FR-015 -- pre-fill related-languages WS correspondence.

    Returns a tuple of ``WSMappingChoice`` rows (all ``WSChoice.MAP``, never
    CREATE/SKIP -- FR-014) for the source vernacular WSs that are *not* already
    present in the target by identity and for which a confident target
    correspondence exists:

    * **Primary -> primary** (FR-012): the source primary vernacular defaults to
      the target primary vernacular, even across differing base subtags
      (``eja`` -> ``abc``).
    * **Sub -> sub by suffix** (FR-013): each source sub WS defaults to the
      *unique* target sub WS sharing its subtag suffix relative to each side's
      primary base (``eja-fonipa`` -> ``abc-fonipa`` via shared ``-fonipa``).

    Rows with no confident correspondence -- target has no primary vernacular,
    zero target subs share the suffix, or >1 target sub shares it -- get NO
    choice and are simply omitted (FR-015).  Omitted rows keep
    ``is_complete`` / ``validate`` failing until the user resolves them, so
    confirmation stays gated; the caller seeds these defaults into the mapping
    and the WS wizard collects the remainder.
    """
    if __package__:
        from .models import WSMappingChoice, WSChoice
    else:
        from models import WSMappingChoice, WSChoice
    src_ws = _enumerate_ws(source)
    tgt_ws = _enumerate_ws(target)
    tgt_ids = {w["id"] for w in tgt_ws}

    src_primary = _primary_vernacular(src_ws)
    tgt_primary = _primary_vernacular(tgt_ws)
    src_base = src_primary["id"].split("-", 1)[0] if src_primary else None
    tgt_base = tgt_primary["id"].split("-", 1)[0] if tgt_primary else None

    # Index target vernacular sub WSs by their suffix relative to target base.
    tgt_sub_by_suffix: dict = {}
    if tgt_primary and tgt_base:
        for w in tgt_ws:
            if w["kind"] != WSKind.VERNACULAR or w["id"] == tgt_primary["id"]:
                continue
            tgt_sub_by_suffix.setdefault(
                _subtag_suffix(w["id"], tgt_base), []
            ).append(w["id"])

    choices = []
    for sw in src_ws:
        if sw["id"] in tgt_ids:
            continue  # already present by identity -- not a mismatch
        if sw["kind"] != WSKind.VERNACULAR:
            continue  # analysis defaults are identity-only; no correspondence guess
        if src_primary is None or tgt_primary is None:
            continue  # missing primary vernacular on either side -> unresolved (FR-015)
        if sw["id"] == src_primary["id"]:
            choices.append(WSMappingChoice(
                source_ws_id=sw["id"],
                source_ws_kind=sw["kind"],
                choice=WSChoice.MAP,
                target_ws_id=tgt_primary["id"],
            ))
            continue
        matches = tgt_sub_by_suffix.get(_subtag_suffix(sw["id"], src_base), [])
        if len(matches) == 1:  # unique correspondence only (FR-013); 0 or >1 -> unresolved
            choices.append(WSMappingChoice(
                source_ws_id=sw["id"],
                source_ws_kind=sw["kind"],
                choice=WSChoice.MAP,
                target_ws_id=matches[0],
            ))
    return tuple(choices)


def _primary_of(ws_list):
    """Primary WS of a same-kind list: the bare (no ``-``) tag, else the
    shortest-Id (deterministic tie-break). ``None`` for an empty list.

    Unlike ``_primary_vernacular`` this does NOT filter by kind -- the caller
    passes an already-kind-filtered list, so it works for vernacular OR analysis.
    """
    if not ws_list:
        return None
    for w in ws_list:
        if "-" not in w["id"]:
            return w
    return min(ws_list, key=lambda w: (len(w["id"]), w["id"]))


def _common_prefix_len(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _closest_sub(src_suffix: str, tgt_subs):
    """Pick the closest target sub Id for ``src_suffix`` from ``tgt_subs`` (a
    list of ``(target_id, target_suffix)``). Exact-suffix match wins; otherwise
    the longest shared suffix prefix; deterministic tie-break by target Id.
    Returns ``None`` only when ``tgt_subs`` is empty."""
    best = None
    best_key = None
    for tid, tsuf in sorted(tgt_subs, key=lambda t: t[0]):
        key = (tsuf == src_suffix, _common_prefix_len(src_suffix, tsuf))
        if best_key is None or key > best_key:
            best_key, best = key, tid
    return best


def closest_ws_defaults(source, target) -> dict:
    """Best-effort WS correspondence for the selection wizard (user policy).

    Per WS kind (vernacular, then analysis):
      * source **primary** -> target **primary** of the same kind (always, even
        across differing base language subtags, e.g. ``eja`` -> ``abc``);
      * source **variants** are matched **one-to-one** to target variants,
        closest first (exact subtag suffix, then nearest shared suffix), top-down
        -- each target variant is consumed at most once;
      * when the source has **more variants than the target** (or the target has
        none), the leftover source variants are proposed as **new** target WSs
        created **under the target primary's base language subtag** -- the source
        suffix is rebased onto the target base (``eja-x-emic`` -> create
        ``abc-x-emic``), never onto the source base, so a language is not split
        across two base subtags.

    Returns ``{source_ws_id: (choice, target_ws_id)}`` where ``choice`` is
    ``"map"`` (an existing target WS) or ``"create"`` (a new WS to add under the
    target primary base). Identity rows (source Id already present in the target)
    are omitted -- the wizard maps those to themselves directly.

    **The result is injective**, including across the identity rows this
    function omits. It has to be: `WSMapping` rejects a non-1:1 mapping, and
    two source writing systems sharing one target would merge two languages'
    text into one field. The `claimed` set below is what makes that a property
    of the whole proposal rather than of the variant passes alone -- a mapping
    that is 1:1 within each pass but collides with an identity row is exactly
    the defect this seeds against (source `en`+`swh` analysis, target `en`:
    `en` maps to itself by identity while `swh` was rebased onto the target
    base `en`, and the wizard raised `WS mapping not 1:1` at dry-run time).
    """
    src_ws = _enumerate_ws(source)
    tgt_ws = _enumerate_ws(target)
    tgt_ids = {w["id"] for w in tgt_ws}
    out: dict = {}
    # Targets the wizard will already spend on identity rows (`ws_id in
    # self._target_ws_ids -> MAP to it`). They are omitted from `out`, so
    # nothing here would otherwise know they are taken.
    claimed: set = {w["id"] for w in src_ws if w["id"] in tgt_ids}
    for kind in (WSKind.VERNACULAR, WSKind.ANALYSIS):
        src_k = [w for w in src_ws if w["kind"] == kind]
        tgt_k = [w for w in tgt_ws if w["kind"] == kind]
        src_primary = _primary_of(src_k)
        tgt_primary = _primary_of(tgt_k)
        if src_primary is None or tgt_primary is None:
            continue
        src_base = src_primary["id"].split("-", 1)[0]
        tgt_base = tgt_primary["id"].split("-", 1)[0]

        # primary -> primary (skip identity; wizard maps it to itself).
        # `claimed` is what stops the bridge from stealing a target another
        # source WS already owns: with source `en`+`swh` and target `en`, the
        # analysis primary bridge would hand `en` to a second claimant. A
        # primary that cannot bridge is created under its own tag -- rebasing it
        # is what merged two languages in the first place.
        if src_primary["id"] not in tgt_ids:
            if tgt_primary["id"] not in claimed:
                out[src_primary["id"]] = ("map", tgt_primary["id"])
                claimed.add(tgt_primary["id"])
            else:
                out[src_primary["id"]] = ("create", src_primary["id"])
                claimed.add(src_primary["id"])

        # source variants (top-down order), excluding the primary and any that
        # already exist identically in the target.
        src_vars = [
            (w["id"], _subtag_suffix(w["id"], src_base))
            for w in src_k
            if w["id"] != src_primary["id"] and w["id"] not in tgt_ids
        ]
        # available target variants (consumed one-to-one below).
        avail = [
            (w["id"], _subtag_suffix(w["id"], tgt_base))
            for w in tgt_k
            if w["id"] != tgt_primary["id"]
        ]
        # `used` tracks consumption of THIS kind's target variants; `claimed`
        # tracks every target id spoken for by any rule or identity row. Both
        # are needed: `used` is what keeps the one-to-one variant matching
        # top-down, `claimed` is what keeps it 1:1 against everything else.
        used: set = set()

        # Pass 1: exact-suffix matches, one-to-one.
        for sid, suf in src_vars:
            if sid in out:
                continue
            for tid, tsuf in avail:
                if tid not in used and tid not in claimed and tsuf == suf:
                    out[sid] = ("map", tid)
                    used.add(tid)
                    claimed.add(tid)
                    break

        # Pass 2: closest remaining target variant, one-to-one, top-down.
        for sid, suf in src_vars:
            if sid in out:
                continue
            remaining = [(tid, tsuf) for tid, tsuf in avail
                         if tid not in used and tid not in claimed]
            if not remaining:
                break
            best = _closest_sub(suf, remaining)
            out[sid] = ("map", best)
            used.add(best)
            claimed.add(best)

        # Pass 3: leftovers -> CREATE under the target primary base (rebase the
        # source suffix onto tgt_base; never split the language onto src_base).
        #
        # An EMPTY suffix means this Id does not extend the source base at all,
        # so it is a different language rather than a variant of the primary --
        # `swh` beside a primary of `en`. Rebasing that yields the bare target
        # base and proposes merging Swahili into English; it is created under its
        # own tag instead. A rebased tag that is already spoken for is likewise
        # created rather than merged: "map to the existing tag" is only right
        # when nothing else is mapping there.
        for sid, suf in src_vars:
            if sid in out:
                continue
            proposed = (tgt_base + suf) if suf else sid
            if proposed in tgt_ids and proposed not in claimed:
                out[sid] = ("map", proposed)
            else:
                if proposed in claimed:
                    proposed = sid
                out[sid] = ("create", proposed)
            claimed.add(proposed)
    return out


def fold_choices_into_ws_mapping(choices, base_mapping):
    """T036 / FR-210 -- convert WSMappingChoice tuple into WSMappingEntry
    rows and merge into `base_mapping`.

    Per FR-211, SKIP choices are NOT folded into the WSMapping (they have
    no target_ws_id).  Callers must thread the original choice tuple
    through Selection.ws_mapping_choices so the planner can detect SKIP
    and emit Skip(UNMAPPED_WS_USER_CHOSE_SKIP).

    Per FR-212, CREATE choices are NOT created here, and the WS wizard
    does not create them either (#43).  An identity mapping
    (source_id -> source_id) is registered with create_in_target=True;
    `api.py::_ensure_writing_systems` (run by `execute_move`) consumes
    that flag and materializes the WS before `transfer.execute`.
    """
    if __package__:
        from .models import WSMappingEntry, WSChoice, coerce_enum
    else:
        from models import WSMappingEntry, WSChoice, coerce_enum

    # Issue #75: `choices` may come from the other import path of `models`
    # (flat vs `gramtrans.Lib.models`), whose enum members compare unequal to
    # the ones imported here. Compare and key by value, never by identity.
    def _kind_key(kind):
        return getattr(kind, "value", kind)

    existing = list(base_mapping.entries) if base_mapping is not None else []
    seen = {(e.source_ws_id, _kind_key(e.source_ws_kind)) for e in existing}
    for c in choices:
        key = (c.source_ws_id, _kind_key(c.source_ws_kind))
        if key in seen:
            continue
        choice = coerce_enum(WSChoice, c.choice)
        if choice == WSChoice.MAP:
            existing.append(WSMappingEntry(
                source_ws_id=c.source_ws_id,
                source_ws_kind=c.source_ws_kind,
                target_ws_id=c.target_ws_id,
                create_in_target=False,
            ))
            seen.add(key)
        elif choice == WSChoice.CREATE:
            existing.append(WSMappingEntry(
                source_ws_id=c.source_ws_id,
                source_ws_kind=c.source_ws_kind,
                target_ws_id=c.source_ws_id,
                create_in_target=True,
            ))
            seen.add(key)
        # WSChoice.SKIP intentionally not folded.
    return WSMapping(entries=tuple(existing))


# ============================================================================
# Target writing-system creation: shared failure record + Preview preflight
# ============================================================================

def ws_create_failure(tag: str, cause: str) -> DroppedItemRecord:
    """Issue #44: the never-silent record for a target writing system that
    could not be (or, at Preview, will not be) created. Every alt in that WS
    is then dropped by `ApplySyncableProperties`.

    Issue #76: a writing system has no LCM GUID, so both GUID fields stay
    empty and the tag identifies it via `owner_label` / `item_name` -- the
    same convention as the GUID-less "ConfigView" records.
    Issue #78: severity "warning" -- a whole writing system's content is lost.
    """
    return DroppedItemRecord(
        owner_kind="WritingSystem",
        owner_guid="",
        owner_label=tag,
        field_name="create_in_target",
        item_name=tag,
        item_guid="",
        reason=(f"target writing system '{tag}' could not be created ({cause}); "
                "content in this writing system is not transferred"),
        severity="warning",
    )


def ws_entries_to_create(ws_mapping) -> list:
    """The `WSMappingEntry` rows flagged `create_in_target` (with a tag)."""
    entries = getattr(ws_mapping, "entries", None) or ()
    return [
        e for e in entries
        if getattr(e, "create_in_target", False) and getattr(e, "target_ws_id", "")
    ]


def active_ws_ids(tgt_ops) -> Optional[Set[str]]:
    """Lower-cased Ids of the target's ACTIVE writing systems (`GetAll()`,
    CurVernWss/CurAnalysisWss -- the view `ApplySyncableProperties` writes
    through), or None when the list cannot be read."""
    try:
        return {str(getattr(w, "Id", "")).lower() for w in tgt_ops.GetAll()}
    except Exception:  # noqa: BLE001
        _log.debug("active_ws_ids: active WS list unreadable", exc_info=True)
        return None


#: `ws_create_state` outcomes (flexicon >= 4.8.0, issue #250).
WS_ACTIVE = "active"            # already active in the target -- nothing to do
WS_ACTIVATE = "activate"        # stored (LDML) but inactive -- `Create` activates it
WS_CREATE = "create"            # absent everywhere -- `Create` makes a new one
WS_UNDETERMINED = "undetermined"  # active set AND `Exists()` both failed

_FLOOR_MSG = ("flexicon %s is too old: WritingSystemOperations.ExistsInStore is "
              "missing. GramTrans requires pyflexicon>=4.8.0 (flexicon issue "
              "#250: Exists() is active-only, Create() activates a stored "
              "writing system, ExistsInStore() checks the LDML store). "
              "Upgrade with: pip install -U \"pyflexicon>=4.8.0\"")


def _flexicon_version() -> str:
    try:
        import flexicon
        return str(getattr(flexicon, "__version__", "") or "(unknown version)")
    except Exception:  # noqa: BLE001
        return "(unknown version)"


def ws_is_active(tgt_ops, tag: str) -> bool:
    """True when `tag` is NOW active in the target: re-reads `GetAll()`
    (never a cached set), falling back to `Exists()` when the list is
    unreadable. False when neither can say."""
    active = active_ws_ids(tgt_ops)
    if active is not None:
        return tag.lower() in active
    try:
        return bool(tgt_ops.Exists(tag))
    except Exception:  # noqa: BLE001
        _log.debug("ws_is_active: Exists(%r) failed", tag, exc_info=True)
        return False


def require_ws_store_support(tgt_ops) -> None:
    """One-time up-front floor check: raise RuntimeError (naming pyflexicon
    >= 4.8.0) when `tgt_ops` lacks `ExistsInStore`, so a too-old flexicon fails
    loudly even when every tag is already active (and `ws_create_state` would
    never reach its per-tag probe). Called by both Preview and Move."""
    if not hasattr(tgt_ops, "ExistsInStore"):
        raise RuntimeError(_FLOOR_MSG % _flexicon_version())


def ws_create_state(tgt_ops, tag: str, active: Optional[Set[str]]) -> Tuple[str, str]:
    """Classify one `create_in_target` tag as `(state, reason)`; `reason` is
    non-empty only for `WS_UNDETERMINED`. Shared by Move's `api._ensure_writing_
    systems` and Preview's `preflight_ws_creates`.

    flexicon >= 4.8.0 semantics (issue #250): `Exists()` is ACTIVE-only,
    `ExistsInStore()` checks the whole LDML store, and `Create()` REUSES a
    stored-but-inactive LDML and only activates it.

    * `WS_ACTIVE`   -- tag is in `active` (the `GetAll()` set), or, when
      `active` is None, `Exists()` is True.
    * `WS_ACTIVATE` -- not active but `ExistsInStore()` is True.
    * `WS_CREATE`   -- absent everywhere.
    * `WS_UNDETERMINED` -- `active` is None AND `Exists()` raised.

    Raises RuntimeError (naming the floor) when flexicon lacks
    `ExistsInStore`; there is deliberately no fallback to old behaviour."""
    if active is not None:
        if tag.lower() in active:
            return WS_ACTIVE, ""
    else:
        try:
            if tgt_ops.Exists(tag):
                return WS_ACTIVE, ""
        except Exception as exc:  # noqa: BLE001
            _log.debug("ws_create_state: Exists(%r) failed with the active list "
                       "unreadable", tag, exc_info=True)
            return WS_UNDETERMINED, (f"could not determine whether '{tag}' is "
                                     f"active ({type(exc).__name__}: {exc})")
    probe = getattr(tgt_ops, "ExistsInStore", None)
    if probe is None:
        raise RuntimeError(_FLOOR_MSG % _flexicon_version())
    try:
        in_store = bool(probe(tag))
    except Exception:  # noqa: BLE001
        _log.debug("ws_create_state: ExistsInStore(%r) failed; will attempt Create",
                   tag, exc_info=True)
        return WS_CREATE, ""
    return (WS_ACTIVATE, "") if in_store else (WS_CREATE, "")


def ws_activate_notice(tag: str) -> DroppedItemRecord:
    """Preview's INFO record: `tag` is stored but inactive in the target and
    Move will activate it (not create it). Not a loss, hence severity info."""
    return DroppedItemRecord(
        owner_kind="WritingSystem",
        owner_guid="",
        owner_label=tag,
        field_name="activate_in_target",
        item_name=tag,
        item_guid="",
        reason=f"will activate stored writing system '{tag}'",
        severity="info",
    )


def preflight_ws_creates(target, ws_mapping) -> list:
    """Issue #78: Preview's read-only prediction of what
    `api._ensure_writing_systems` will do, as `DroppedItemRecord`s:

    * `WS_ACTIVATE`     -> INFO "will activate stored writing system 'x'"
    * `WS_UNDETERMINED` -> WARNING (via `ws_create_failure`)
    * `WS_ACTIVE` / `WS_CREATE` -> nothing.

    Never writes (Principle III): it reads the active list, `Exists()` and
    `ExistsInStore()` only. One record per tag, like Move (a tag repeated in
    the mapping is simulated as active after its first pass). A create LCM
    itself refuses cannot be predicted here and still surfaces at Move.

    Fail-soft when flexicon cannot be constructed, but a flexicon below the
    4.8.0 floor raises RuntimeError (loud)."""
    to_create = ws_entries_to_create(ws_mapping)
    if not to_create or target is None:
        return []
    try:
        from flexicon import WritingSystemOperations
        tgt_ops = WritingSystemOperations(target)
    except Exception as exc:  # noqa: BLE001 -- Preview is fail-soft
        _log.debug("preflight_ws_creates: WritingSystemOperations unavailable (%s)",
                   exc, exc_info=True)
        return []
    require_ws_store_support(tgt_ops)
    active = active_ws_ids(tgt_ops)
    seen: Set[str] = set()
    out = []
    for e in to_create:
        tag = str(e.target_ws_id)
        if tag.lower() in seen:
            continue
        seen.add(tag.lower())
        state, reason = ws_create_state(tgt_ops, tag, active)
        if state == WS_ACTIVATE:
            out.append(ws_activate_notice(tag))
        elif state == WS_UNDETERMINED:
            out.append(ws_create_failure(tag, reason))
        if active is not None:
            active.add(tag.lower())  # Move's Create/skip leaves it active
    return out


# ============================================================================
# Issue #305: source writing systems the DATA uses, active or not
# ============================================================================

@dataclass(frozen=True)
class SourceWSUsage:
    """One writing system holding text in the source project."""
    tag: str
    kind: WSKind
    alternatives: int   # multistring alternatives in the whole project
    active: bool        # listed among the project's current writing systems
    # Built-in (non-custom-field) alternatives; equals `alternatives` when custom
    # field names could not be read from the source handle (#335).
    builtin_alternatives: int = 0


#: One multilingual alternative in a `.fwdata` file.
_ALTERNATIVE_RE = re.compile(rb'<A(?:Uni|Str) ws="([^"]+)"')
#: Element opens/closes that carry field structure (not `AUni` / `AStr` leaves).
_FWDATA_TAG_RE = re.compile(rb'<(/?)([A-Za-z][\w.-]*)')
_FWDATA_CUSTOM_OPEN_RE = re.compile(rb'<Custom\b')
_FWDATA_CUSTOM_CLOSE_RE = re.compile(rb'</Custom\b')
_FWDATA_STRUCT_TAGS = frozenset({b"AUni", b"AStr", b"Run", b"Uni"})

_CUSTOM_FIELD_OWNER_CLASSES = (
    "LexEntry", "LexSense", "LexExampleSentence", "MoForm",
)


def _custom_field_label(rec) -> Optional[str]:
    if isinstance(rec, str):
        return rec or None
    if isinstance(rec, (tuple, list)):
        if len(rec) >= 2 and isinstance(rec[1], str):
            return rec[1] or None
        rec = rec[-1] if rec else None
    if rec is None:
        return None
    if isinstance(rec, str):
        return rec or None
    return getattr(rec, "Label", None) or getattr(rec, "Name", None) or getattr(rec, "name", None)


def _source_custom_field_labels(source) -> Optional[FrozenSet[str]]:
    """Custom-field element names in the source `.fwdata`, or None when unreadable."""
    try:
        proj = source if getattr(source, "CustomFields", None) else getattr(source, "project", source)
    except Exception:  # noqa: BLE001
        return None
    cf_ops = getattr(proj, "CustomFields", None)
    if cf_ops is None:
        return None
    names: Set[str] = set()
    any_class_ok = False
    for cls in _CUSTOM_FIELD_OWNER_CLASSES:
        try:
            rows = list(cf_ops.GetAllFields(cls))
        except Exception:  # noqa: BLE001
            continue
        any_class_ok = True
        for rec in rows:
            label = _custom_field_label(rec)
            if label:
                names.add(label)
    return frozenset(names) if any_class_ok else None


def _mapped_source_ws_tags(ws_mapping) -> Set[str]:
    if ws_mapping is None:
        return set()
    return {e.source_ws_id
            for e in (getattr(ws_mapping, "entries", None) or ())
            if getattr(e, "target_ws_id", None)}


@lru_cache(maxsize=8)
def _count_alternatives(
    path: str,
    custom_labels_key: tuple,
    _mtime_ns: int,
    _size: int,
) -> tuple:
    """Per-tag totals from `.fwdata`: (tag, alternatives, builtin_alternatives).

    ``builtin`` excludes alternatives inside ``<Custom>`` wrappers (and, when the
    source field catalog is readable, legacy element-named custom fields).
    """
    custom_labels = frozenset(custom_labels_key) if custom_labels_key else None
    custom_b = ({lbl.encode("utf-8") for lbl in custom_labels}
                if custom_labels is not None else None)
    total: Counter = Counter()
    builtin: Counter = Counter()
    stack: list[bytes] = []
    custom_depth = 0

    def _in_custom_field() -> bool:
        if custom_depth > 0 or b"Custom" in stack:
            return True
        if not custom_b:
            return False
        return any(frame in custom_b for frame in stack)

    with open(path, "rb") as f:
        for line in f:
            pos = 0
            while pos < len(line):
                alt = _ALTERNATIVE_RE.search(line, pos)
                custom_open = _FWDATA_CUSTOM_OPEN_RE.search(line, pos)
                custom_close = _FWDATA_CUSTOM_CLOSE_RE.search(line, pos)
                tag = _FWDATA_TAG_RE.search(line, pos)
                candidates = [(m.start(), "alt", m) for m in (alt,) if m]
                for m in (custom_open, custom_close, tag):
                    if m is not None:
                        kind = "custom_open" if m is custom_open else (
                            "custom_close" if m is custom_close else "tag")
                        candidates.append((m.start(), kind, m))
                if not candidates:
                    break
                candidates.sort(key=lambda t: t[0])
                _, kind, match = candidates[0]
                if kind == "custom_open":
                    custom_depth += 1
                    pos = match.end()
                    continue
                if kind == "custom_close":
                    custom_depth = max(0, custom_depth - 1)
                    pos = match.end()
                    continue
                if kind == "tag":
                    close, raw = match.groups()
                    name = raw.split(b":")[-1]
                    pos = match.end()
                    if name in _FWDATA_STRUCT_TAGS:
                        continue
                    if close:
                        if stack and stack[-1] == name:
                            stack.pop()
                    else:
                        stack.append(name)
                    continue
                ws = match.group(1)
                total[ws] += 1
                if not _in_custom_field():
                    builtin[ws] += 1
                pos = match.end()
    rows = []
    for ws_b, n in total.items():
        tag = ws_b.decode("utf-8")
        rows.append((tag, n, builtin[ws_b]))
    return tuple(rows)


def _loadable_tags(source) -> Optional[Set[str]]:
    """Tags the open project can address (its writing-system MANAGER), or None
    when unreadable. `ServiceLocator.WritingSystems.AllWritingSystems` is not
    this list: it holds only the analysis and vernacular lists, so it omits
    exactly the writing systems #305 is about."""
    try:
        manager = source.project.ServiceLocator.WritingSystemManager
        return {str(ws.Id) for ws in manager.WritingSystems}
    except Exception:  # noqa: BLE001
        _log.debug("source WS manager unreadable", exc_info=True)
        return None


def source_ws_usage(source) -> Tuple[SourceWSUsage, ...]:
    """Every writing system with text in the source project, most used first.

    Counts come from the saved `.fwdata` file (one read-only pass, cached):
    the source is never modified, and flexicon's own enumeration is
    active-only. Counts cover the whole project, not the current selection.
    Returns `()` for a handle with no project file (host-free fakes).

    A tag in the file that the open project cannot address is left out (LCM
    did not load that text, so no mapping could carry it) and logged.

    Kind: the project's own vernacular/analysis lists decide for an active
    writing system. An inactive one is in neither, so it is VERNACULAR when it
    shares the base language of an active vernacular (`etu-fonipa` beside
    `etu`), else ANALYSIS."""
    try:
        path = str(source.project.ProjectId.Path)
        st = os.stat(path)
        labels = _source_custom_field_labels(source)
        label_key = tuple(sorted(labels)) if labels is not None else ()
        counts = _count_alternatives(path, label_key, st.st_mtime_ns, st.st_size)
    except Exception:  # noqa: BLE001 -- no file behind this handle
        _log.debug("source_ws_usage: no readable project file", exc_info=True)
        return ()
    loadable = _loadable_tags(source)
    active = {w["id"]: w["kind"] for w in _enumerate_ws(source)}
    vern_bases = {t.split("-", 1)[0] for t, k in active.items()
                  if k == WSKind.VERNACULAR}
    out = []
    for tag, n, n_builtin in counts:
        if loadable is not None and tag not in loadable:
            _log.warning("source_ws_usage: %d alternative(s) in %r are in the "
                         "project file but were not loaded by FieldWorks", n, tag)
            continue
        kind = active.get(tag)
        if kind is None:
            kind = (WSKind.VERNACULAR if tag.split("-", 1)[0] in vern_bases
                    else WSKind.ANALYSIS)
        out.append(SourceWSUsage(tag, kind, n, tag in active, n_builtin))
    return tuple(sorted(out, key=lambda u: (-u.alternatives, u.tag)))


def inactive_source_ws(source) -> Tuple[SourceWSUsage, ...]:
    """The `source_ws_usage` rows the source project does not list as active."""
    return tuple(u for u in source_ws_usage(source) if not u.active)


def ws_usage_losses(source, target, ws_mapping, ws_choices=()) -> list:
    """Issue #305: one `DroppedItemRecord` per source writing system whose text
    this run will not carry. Read-only; Preview computes it and Move folds it
    into the RunReport (`models.move_blind_plan_drops`).

    * Not mapped, and the target has no active writing system with that tag:
      skipped by the operator when `ws_choices` says so, else simply unmapped.
    * Inactive in the source and NOT mapped: built-in field text is lost.
      Since issue #305 Layer 1 the transfer reads stored-but-inactive
      alternatives (`Lib/sync_props.py`) and carries them when the operator
      MAPs/CREATEs the tag (the target writing system is ensured before any
      write; a failed ensure reports its own `ws_create_failure`), so a
      mapped inactive tag yields NO loss record here. Custom-field values
      may still transfer (#306) and are excluded from the count (#335)."""
    usage = source_ws_usage(source)
    if not usage:
        return []
    mapped = _mapped_source_ws_tags(ws_mapping)
    skipped = operator_skipped_ws_tags(ws_choices)
    target_ids = {w["id"].lower() for w in _enumerate_ws(target)}
    out = []
    for u in usage:
        unmapped = u.tag not in mapped
        if unmapped and u.tag in skipped:
            code, severity = SkipReason.UNMAPPED_WS_USER_CHOSE_SKIP, "info"
            why = "skipped on the Writing Systems page"
            alt_count = u.alternatives
            field_phrase = "text"
        elif not u.active:
            if not unmapped:
                # MAP/CREATE row: Layer 1 reads the stored alternatives and
                # the ensured target writing system receives them (#305).
                continue
            n_builtin = u.builtin_alternatives
            if n_builtin <= 0:
                continue
            code, severity = SkipReason.UNMAPPED_WS, "warning"
            why = ("inactive in the source project and not mapped on the "
                   "Writing Systems page (custom-field values may still "
                   "transfer); map or create it there to transfer its "
                   "built-in field text")
            alt_count = n_builtin
            field_phrase = "built-in field text"
        elif u.active and (not unmapped or u.tag.lower() in target_ids):
            continue
        else:
            code, severity = SkipReason.UNMAPPED_WS, "warning"
            why = "not mapped, and the target has no such writing system"
            alt_count = u.alternatives
            field_phrase = "text"
        out.append(DroppedItemRecord(
            owner_kind="WritingSystem",
            owner_guid="",
            owner_label=u.tag,
            field_name="source_alternatives",
            item_name=u.tag,
            item_guid="",
            reason=(f"{code.value}: {field_phrase} in writing system "
                    f"'{u.tag}' is not transferred ({why}); the source "
                    f"project holds {alt_count} "
                    f"{'built-in alternative(s)' if field_phrase != 'text' else 'alternative(s)'} "
                    f"in it"),
            severity=severity,
            origin=DROP_ORIGIN_WS_USAGE,
        ))
    return out
