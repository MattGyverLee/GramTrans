"""Import Residue tag (data-model.md E5, spec.md FR-010 / Q5).

Dual-carrier strategy per research.md R7:
- Carrier A: `LiftResidue` field on Lex* / MoForm / MoMorphSynAnalysis classes.
- Carrier B: append to inherited `Description` multistring with `[GT-Tag]:` marker
  prefix on classes that lack a residue field.

The dispatcher `apply_residue(obj, ws, tag, residue_class_table)` picks A or B
by consulting the Carrier-A class-name lookup table (passed in by the caller so
this module stays decoupled from LCM imports).

Tag wire format: `GT|<run_id>|<source_project_name>|<iso_timestamp>`.
"""
from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Optional

if __package__:
    from .verified_write import verified_write as _verified_write
else:  # pragma: no cover
    from verified_write import verified_write as _verified_write  # type: ignore

_log = logging.getLogger("gramtrans.Lib.residue")

_GT_TAG_LINE_MARKER = "[GT-Tag]: "
_RUN_ID_PATTERN = re.compile(r"^GT-\d{8}-\d{6}$")
_SNAP_PREFIX = "snap="
_MERGE_PREFIX = "merge="


# Carrier-A class names (research.md R7 — validated 2026-06-19).
# These LCM interfaces expose a `LiftResidue` multistring; everything else
# routes to Carrier B (Description-append).
CARRIER_A_CLASSES = frozenset({
    "LexEntry",
    "LexSense",
    "LexEntryRef",
    "LexEtymology",
    "LexExampleSentence",
    "LexPronunciation",
    "LexReference",
    "MoStemAllomorph",
    "MoAffixAllomorph",
    "MoAffixProcess",
    "MoStemMsa",
    "MoInflAffMsa",
    "MoDerivAffMsa",
    "MoUnclassifiedAffixMsa",
    "MoDerivStepMsa",
})


# Feature 026 (texts-wordforms, R8): interlinear-text and wordform-analysis
# classes carry the [GT-Tag] residue marker via Carrier B (Description-append) —
# they do NOT expose LiftResidue, so they are deliberately absent from
# CARRIER_A_CLASSES. Some (StText/StTxtPara, WfiWordform, WfiAnalysis) may also
# lack a Description multistring on the live surface; for those, Carrier B
# degrades gracefully (strict=False) rather than hard-failing — the run report
# is the never-silent backstop (Principle I "fail loudly" is satisfied by the
# report entry, not by raising mid-transfer). Registered here so `apply_residue`
# knows to pass strict=False for these classes without changing behaviour for
# any pre-026 class (which stays strict=True).
CARRIER_B_GRACEFUL_CLASSES = frozenset({
    "Text",
    "StText",
    "StTxtPara",
    "WfiWordform",
    "WfiAnalysis",
})


@dataclass(frozen=True)
class ImportResidueTag:
    """Structured per-object tag (data-model.md E5).

    `prefix` defaults to "GT" and MUST always be "GT"; it is exposed as a
    field so that Carrier-A round-trip parsing can reconstruct an identical
    object, but callers may omit it when constructing directly.
    """
    run_id: str
    source_project_name: str
    timestamp: str
    prefix: str = "GT"
    snapshot_b64: Optional[str] = None  # FR-106: base64(json) of target's
    # pre-overwrite syncable props; absent on additive (Phase 0) runs.
    merge_b64: Optional[str] = None  # Phase 2 (FR-206): base64(json) of the
    # MergeDecisionLog for this object; absent on non-interactive runs.

    def __post_init__(self) -> None:
        if self.prefix != "GT":
            raise ValueError(f"prefix must be 'GT', got {self.prefix!r}")
        if not _RUN_ID_PATTERN.match(self.run_id):
            raise ValueError(f"run_id must match GT-YYYYMMDD-HHMMSS, got {self.run_id!r}")
        # E5 invariant: run_id must match timestamp
        try:
            expected_run_id = datetime.fromisoformat(self.timestamp).strftime("GT-%Y%m%d-%H%M%S")
        except ValueError as exc:
            raise ValueError(f"timestamp is not valid ISO-8601: {self.timestamp!r}") from exc
        if self.run_id != expected_run_id:
            raise ValueError(
                f"run_id {self.run_id!r} does not match timestamp {self.timestamp!r} "
                f"(expected {expected_run_id!r})"
            )

    @classmethod
    def make(cls, run_id: str, source_project_name: str, timestamp: str) -> "ImportResidueTag":
        return cls(run_id=run_id, source_project_name=source_project_name, timestamp=timestamp)

    def serialize(self) -> str:
        parts = [
            f"{self.prefix}|{self.run_id}|{self.source_project_name}|{self.timestamp}"
        ]
        if self.snapshot_b64:
            parts.append(f"{_SNAP_PREFIX}{self.snapshot_b64}")
        if self.merge_b64:
            parts.append(f"{_MERGE_PREFIX}{self.merge_b64}")
        return "|".join(parts)

    def with_snapshot(self, props: dict) -> "ImportResidueTag":
        """FR-106: return a tag clone with `props` encoded as base64(json)
        into snapshot_b64. JSON serialization is lossy — non-stringifiable
        values are coerced to repr() so the snapshot is best-effort audit
        trail rather than a reversible undo."""
        try:
            # Baseline must be the user's data, not our own earlier tag lines
            # (else each update nests the previous tag, snap= included).
            props = strip_residue_props(props)
            raw = json.dumps(props, default=repr, sort_keys=True).encode("utf-8")
        except (TypeError, ValueError):
            raw = json.dumps({"_snapshot_error": "unserializable_props"}).encode("utf-8")
        b64 = base64.b64encode(raw).decode("ascii")
        return replace(self, snapshot_b64=b64)

    def decode_snapshot(self) -> Optional[dict]:
        """Recover the snapshot dict from snapshot_b64, or None if absent."""
        if not self.snapshot_b64:
            return None
        try:
            raw = base64.b64decode(self.snapshot_b64.encode("ascii"))
            return json.loads(raw.decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            return None

    def with_merge_log(self, log) -> "ImportResidueTag":
        """Phase 2 (FR-206): return a tag clone with `log.to_json()` encoded
        as base64 into merge_b64.  `log` is a MergeDecisionLog (typed
        loosely to avoid an import cycle with models)."""
        raw = log.to_json().encode("utf-8")
        b64 = base64.b64encode(raw).decode("ascii")
        return replace(self, merge_b64=b64)

    def decode_merge_log(self):
        """Recover the MergeDecisionLog from merge_b64, or None if absent /
        corrupted.  FR-215: a corrupted tag returns None rather than raising
        so callers fall back to fresh-prompt behaviour.
        """
        if not self.merge_b64:
            return None
        try:
            raw = base64.b64decode(self.merge_b64.encode("ascii"))
            s = raw.decode("utf-8")
            # Lazy import to avoid cycle with models.py.
            if __package__:
                from .models import MergeDecisionLog
            else:
                from models import MergeDecisionLog
            return MergeDecisionLog.from_json(s)
        except (ValueError, json.JSONDecodeError, KeyError, TypeError):
            return None

    @classmethod
    def parse(cls, s: Optional[str]) -> Optional["ImportResidueTag"]:
        """Recover an ImportResidueTag from either Carrier A (raw tag string)
        or Carrier B (multi-line Description with the `[GT-Tag]:` marker line).
        Returns None if no GramTrans tag is detectable."""
        if not s:
            return None
        marker_idx = s.rfind(_GT_TAG_LINE_MARKER)
        if marker_idx >= 0:
            start = marker_idx + len(_GT_TAG_LINE_MARKER)
            end = s.find("\n", start)
            line = (s[start:end] if end >= 0 else s[start:]).strip()
        else:
            lines = s.splitlines() or [s]
            line = lines[0].strip()
        parts = line.split("|")
        # Phase 2: accept 4, 5, or 6 segments.  Optional segments 5+ are
        # recognised by prefix, not column position; `snap=` MUST precede
        # `merge=` if both are present.
        if len(parts) < 4 or len(parts) > 6 or parts[0] != "GT":
            return None
        if not _RUN_ID_PATTERN.match(parts[1]):
            return None
        snapshot_b64 = None
        merge_b64 = None
        seen_merge = False
        for seg in parts[4:]:
            if seg.startswith(_SNAP_PREFIX):
                if snapshot_b64 is not None or seen_merge:
                    return None  # snap= must appear at most once, before merge=
                snapshot_b64 = seg[len(_SNAP_PREFIX):] or None
            elif seg.startswith(_MERGE_PREFIX):
                if merge_b64 is not None:
                    return None  # merge= must appear at most once
                seen_merge = True
                merge_b64 = seg[len(_MERGE_PREFIX):] or None
            else:
                return None  # unknown segment prefix
        try:
            return cls(prefix="GT", run_id=parts[1],
                       source_project_name=parts[2], timestamp=parts[3],
                       snapshot_b64=snapshot_b64,
                       merge_b64=merge_b64)
        except ValueError:
            return None


# ============================================================================
# Carrier dispatchers — these import the LCM cast helpers lazily so the module
# remains import-safe outside FlexTools (unit tests can exercise serialize/parse
# without flexicon / pythonnet on the path).
# ============================================================================

def class_uses_carrier_a(class_name: str) -> bool:
    """Pure-Python dispatch helper. Callers pass the LCM ClassName string
    (e.g. obj.ClassName) and we look it up. No LCM import required."""
    return class_name in CARRIER_A_CLASSES


def apply_carrier_a(obj, ws, tag: ImportResidueTag) -> bool:
    """Carrier A: write `tag.serialize()` to `obj.LiftResidue` at writing
    system `ws`. `obj` MUST be a concrete-typed LCM object exposing
    `LiftResidue` (Lex*, MoForm, IMo*Msa classes).

    Handles five observable LiftResidue shapes:
    - attribute absent on object   -> returns False (let Carrier B handle)
    - attribute is None            -> returns False (let Carrier B handle)
    - attribute is str (empty)     -> setattr path, returns True
    - attribute is str (populated) -> setattr overwrites, returns True
    - attribute is a multistring   -> set_String path, returns True
      (a genuine .NET multistring gets an ITsString; a duck-typed one
      gets the plain serialized text)

    In LCM 9.x, every Carrier-A class (ILexEntry, ILexSense,
    ILexExampleSentence, ILexReference, IMoForm, IMo*Msa, ...) exposes
    LiftResidue as a plain Unicode single-string, not an ITsMultiString.
    The old code called lift.set_String() unconditionally, which silently
    failed (AttributeError swallowed) on those types.  The fix checks for
    set_String before calling it, and falls back to setattr otherwise.

    Issue #56: the multistring branch decides between an ITsString write
    and a plain-text write on WHAT `LiftResidue` IS (`_is_dotnet_object`),
    never on whether `SIL.LCModel.Core.Text` happens to be importable in
    this process. `TsStringUtils.MakeString` succeeds for a plain `str`, so
    keying on the import silently handed a real .NET ITsString to any
    duck-typed fake once flexicon had loaded the SIL assemblies. Same shape
    as `reversals._set_reversal_form_alt`; `apply_carrier_b` already writes
    plain text to duck-typed multistrings.

    Returns True if the write succeeded, False if LiftResidue was absent
    or None (uninitialized) -- callers can fall through to Carrier B in that
    case.
    """
    _MISSING = object()
    lift = getattr(obj, "LiftResidue", _MISSING)
    if lift is _MISSING:
        return False  # attribute absent entirely
    setter = getattr(lift, "set_String", None)
    if callable(setter):
        if __package__:
            from .texts import _is_dotnet_object
        else:
            from texts import _is_dotnet_object  # type: ignore
        text = tag.serialize()
        got_box: list = []

        def _read_lift() -> bool:
            got = None
            if not _is_dotnet_object(lift):
                calls = getattr(lift, "calls", None)
                if calls:
                    for ws_arg, val_arg in reversed(calls):
                        if ws_arg == ws:
                            if isinstance(val_arg, str):
                                got = val_arg
                            else:
                                got = getattr(val_arg, "Text", None)
                            break
            else:
                getter = getattr(lift, "get_String", None)
                if callable(getter):
                    try:
                        ts = getter(ws)
                    except Exception:  # noqa: BLE001 -- verifies nothing
                        ts = None
                    if ts is not None:
                        try:
                            if __package__:
                                from . import categories as _categories
                            else:  # pragma: no cover
                                import categories as _categories  # type: ignore
                            got = _categories._tss_read_text(ts)
                        except Exception:  # noqa: BLE001 -- verifies nothing
                            got = getattr(ts, "Text", None)
            got_box[:] = [got]
            return got == text

        def _write_lift() -> None:
            if _is_dotnet_object(lift):
                from SIL.LCModel.Core.Text import TsStringUtils  # lazy -- host-only
                setter(ws, TsStringUtils.MakeString(text, ws))
            else:
                setter(ws, text)  # duck-typed multistring: plain text

        ok, detail = _verified_write(
            _write_lift, _read_lift, label="LiftResidue",
            catch=(Exception,), log=_log)
        if not ok:
            if "returned normally" in detail:
                got = got_box[0] if got_box else None
                detail = (
                    "LiftResidue absent on read-back after write"
                    if got is None
                    else f"read-back differs (got {got!r}, wanted {text!r})")
            _log.warning("apply_carrier_a: WRITE_FAILED: %s", detail)
            return False
        return True
    # lift is None, str (empty or populated), or some other non-multistring
    # value.  For Unicode single-string properties (ILexEntry /
    # IMoAffixAllomorph / IMoInflAffMsa expose LiftResidue this way in LCM
    # 9.x), None means "not yet set" -- setattr is the correct write.  Try
    # setattr; bail to Carrier B only if it raises (e.g. truly read-only).
    try:
        setattr(obj, "LiftResidue", tag.serialize())
        return True
    except Exception:
        return False


def apply_carrier_b(obj, ws, tag: ImportResidueTag, strict: bool = True) -> bool:
    """Carrier B with a `strict` flag. Set strict=False to make the
    no-Description case a warning instead of an error (used by the residue
    dispatcher's fallback path)."""
    desc = getattr(obj, "Description", None)
    if desc is None:
        if strict:
            raise TypeError(
                f"Carrier B object {type(obj).__name__} has no Description attribute; "
                "either use Carrier A (LiftResidue) or extend the residue dispatcher."
            )
        return False
    existing = desc.get_String(ws).Text or ""
    # Idempotent within a run (issue #87): one tag line per run id per object.
    # First stamp wins -- it may carry the pre-update `snap=` undo baseline.
    if _has_tag_line_for_run(existing, tag.run_id):
        return True
    # Always append exactly two newlines + tag line (never conditional on the
    # existing tail) so strip_residue_text removes exactly that and no more.
    # An empty Description keeps the historical single-newline lead-in.
    sep = "\n\n" if existing else "\n"
    desc.set_String(
        ws,
        f"{existing}{sep}{_GT_TAG_LINE_MARKER}{tag.serialize()}",
    )
    return True


# ============================================================================
# Residue-aware comparison helpers (issue #87, cycle 3)
# ============================================================================
# A Carrier-B object's Description carries OUR OWN `[GT-Tag]:` line(s). Any
# source-vs-target comparison that sees that line reports a difference the
# user never made, so a re-run "updated" an object it neither created nor
# changed (and the UPDATE write then replaced the line). Compare against the
# target with residue removed.
_LINE_SPLIT = re.compile(r"(\r\n|\n|\u2028)")


def _split_lines(text: str):
    parts = _LINE_SPLIT.split(text)
    lines = parts[0::2]
    seps = parts[1::2] + [""]
    return list(zip(lines, seps))


def _is_tag_line(line: str) -> bool:
    # Line-START match only: user prose that merely mentions "[GT-Tag]: "
    # mid-line is not residue and must be kept.
    return line.startswith(_GT_TAG_LINE_MARKER)


def _has_tag_line_for_run(text: str, run_id: str) -> bool:
    if not isinstance(text, str):
        return False  # duck-typed / mocked Text: no readable residue
    prefix = f"{_GT_TAG_LINE_MARKER}GT|{run_id}|"
    return any(line.startswith(prefix) for line, _ in _split_lines(text or ""))


def residue_lines(text: Optional[str]) -> list:
    """Return the `[GT-Tag]:` lines (line-start matched) in `text`, in order."""
    if not text:
        return []
    return [line for line, _ in _split_lines(text) if _is_tag_line(line)]


def strip_residue_text(text: Optional[str]) -> str:
    """Remove every line-start `[GT-Tag]:` line from `text`, plus the
    separator `apply_carrier_b` wrote before it (two newlines, or the
    legacy single newline lead-in on an empty Description).

    This is the exact inverse of `apply_carrier_b`: the source's own
    trailing whitespace is preserved, and text with no residue line is
    returned unchanged (byte-identical)."""
    if not text:
        return text or ""
    pairs = _split_lines(text)
    if not any(_is_tag_line(line) for line, _ in pairs):
        return text
    kept: list = []
    trim_at = None  # len(kept) right after the last blank-separator pop
    for line, sep in pairs:
        if _is_tag_line(line):
            if kept and kept[-1][0] == "":
                kept.pop()  # the blank separator preceding the tag line
                trim_at = len(kept)
            else:
                trim_at = None
            continue
        kept.append((line, sep))
    # Tag block at the tail: also drop the one end-of-content separator that
    # apply_carrier_b's two-newline lead-in added. Exact inverse: source
    # trailing whitespace (Foo-newline, Foo-CRLF, ...) is preserved.
    if trim_at is not None and len(kept) == trim_at and kept:
        kept[-1] = (kept[-1][0], "")
    return "".join(l + s for l, s in kept)


def strip_residue_props(props):
    """Return a copy of a syncable-properties dict with GramTrans residue
    removed from `Description` (every writing-system alternative).

    A ws alternative that held ONLY residue is dropped (so it compares equal to
    a source with no such alternative). A dict without residue is returned as
    is (same object). Non-dict input and non-Description keys pass through.
    """
    if not isinstance(props, dict):
        return props
    desc = props.get("Description")
    if isinstance(desc, str):
        cleaned = strip_residue_text(desc)
        if cleaned == desc:
            return props
        out = dict(props)
        out["Description"] = cleaned
        return out
    if not isinstance(desc, dict):
        return props
    new_desc = {}
    changed = False
    for ws_key, val in desc.items():
        if isinstance(val, str):
            cleaned = strip_residue_text(val)
            if cleaned != val:
                changed = True
                if not cleaned:
                    continue
                val = cleaned
        new_desc[ws_key] = val
    if not changed:
        return props
    out = dict(props)
    out["Description"] = new_desc
    return out


def restore_residue_history(obj, ws, saved_lines) -> None:
    """After an UPDATE rewrote `obj.Description`, re-append the earlier runs'
    tag lines (`saved_lines`, from `residue_lines` on the pre-write text) so the
    per-object history survives. Idempotent: lines already present are not
    duplicated. No-op for an object without a Description."""
    if not saved_lines:
        return
    desc = getattr(obj, "Description", None)
    if desc is None:
        return
    current = desc.get_String(ws).Text or ""
    present = set(residue_lines(current))
    missing = [ln for ln in saved_lines if ln not in present]
    if not missing:
        return
    block = "\n\n".join(missing)
    if current:
        text = f"{current}\n\n{block}"  # same lead-in as apply_carrier_b
    else:
        text = block
    desc.set_String(ws, text)  # same str write apply_carrier_b uses


# ============================================================================
# Feature 025 (full reversals) -- residue carrier registration (R7 / T017)
# ============================================================================
# `ReversalIndex` (liblcm MasterLCModel.xml class 52, base `CmMajorObject`)
# exposes a `Description` MultiString like every other CmMajorObject --
# Carrier B (`apply_carrier_b`) applies to it unchanged via the default
# dispatch below; it is intentionally NOT added to `CARRIER_A_CLASSES`
# because it has no `LiftResidue` field.
#
# `ReversalIndexEntry` (MasterLCModel.xml class 53, base bare `CmObject`
# -- NOT `CmMajorObject`) has NEITHER `LiftResidue` NOR `Description`: its
# only props are `Subentries`/`PartOfSpeech`/`ReversalForm`/`Senses`. This
# is a genuine no-carrier case (confirmed via the liblcm class hierarchy,
# not just "field absent on this particular test object"). Per research.md
# R7, the fallback for a class with NO carrier at all is: don't attempt to
# tag it (an attempt would hit `apply_carrier_b`'s strict `Description`-
# absent `TypeError`) -- the creation itself, recorded via the run's
# ordinary dropped/created accounting, is the audit trail instead.
# `NO_RESIDUE_CARRIER_CLASSES` lets a caller (`reversals.apply_reversals`)
# check this up front rather than relying on catching that exception.
NO_RESIDUE_CARRIER_CLASSES = frozenset({"ReversalIndexEntry"})


def has_residue_carrier(class_name: str) -> bool:
    """True iff `class_name` has SOME residue carrier (Carrier A or B).

    False for classes registered in `NO_RESIDUE_CARRIER_CLASSES` (R7) --
    callers should skip `apply_residue` entirely for those (no field exists
    to write to) rather than relying on `apply_carrier_b`'s strict
    `TypeError` as the "no carrier" signal.
    """
    return class_name not in NO_RESIDUE_CARRIER_CLASSES


def apply_residue(obj, ws, tag: ImportResidueTag, class_name: Optional[str] = None) -> None:
    """Dispatch to Carrier A or B based on the object's LCM class name.

    If `class_name` is not provided, we read it from `obj.ClassName` (cheap
    in LCM). Carrier-A classes use LiftResidue; everything else falls through
    to Carrier B (Description-append).
    """
    if class_name is None:
        class_name = getattr(obj, "ClassName", None)
    if class_name is None:
        # Only a live LCM object needs the cast. Reading `obj.ClassName` first
        # (as the docstring always promised) keeps a duck-typed object off a
        # cast that can only raise for it: `from SIL.LCModel import` succeeds in
        # any process that has loaded the LCM assemblies, which is a different
        # question from "is this object a .NET object". A genuine live failure
        # still propagates -- unresolvable class = loud, never silent.
        from SIL.LCModel import ICmObject  # lazy
        class_name = ICmObject(obj).ClassName
    if class_uses_carrier_a(class_name):
        if apply_carrier_a(obj, ws, tag):
            return
        # Carrier A's LiftResidue multistring was None (uninitialized on a
        # freshly-created object). Try Carrier B (Description) but don't
        # raise if that's also unavailable — Layer 3 LCM types (ILexEntry,
        # ILexSense, IMoMorphSynAnalysis) expose neither LiftResidue nor
        # Description on a freshly-created object; the residue trail for
        # those objects is recovered from per-allomorph data and the run
        # report.
        apply_carrier_b(obj, ws, tag, strict=False)
        return
    # Feature 026 (R8): text/wordform classes route to Carrier B; those that may
    # lack Description degrade gracefully (strict=False) instead of raising.
    strict = class_name not in CARRIER_B_GRACEFUL_CLASSES
    apply_carrier_b(obj, ws, tag, strict=strict)
