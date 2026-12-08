"""T045g / FR-194: the engine-gap ledger.

A measured per-field loss may be dispositioned as a KNOWN ENGINE GAP only by an
exact (class, field) entry on ``contracts/engine-gap-ledger.json``. This module
holds the loader (with refusals), the matcher (exact, scoped by ``projects``,
stale-aware), the R5 drop-record join with engine-bug-signature refusal
(FR-121), and the fail-closed issue verification gate.

It deliberately does NOT import ``field_dispatch`` (slated for removal) and
does NOT widen ``allowlist.py``: the ledger is distinct from the loss allowlist.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence

LEDGER_NAME = "engine-gap-ledger.json"
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "specs" / \
    "035-fullsweep-fidelity" / "contracts"

REQUIRED_FIELDS = ("id", "class", "field", "issue", "evidence")
OPTIONAL_FIELDS = ("projects",)

#: Absent-from-target (fieldplane.SUB_ABSENT), spelled here to avoid an import
#: cycle; a unit test pins the two equal.
SUB_ABSENT = "absent-from-target"
RULE_LINK = "link"


class LedgerInvalid(ValueError):
    """The ledger cannot stand as written. Maps to ``ALLOWLIST_INVALID`` (exit 8)."""


# ---------------------------------------------------------------------------
# eligibility: ONE predicate, used by the comparator and by the census filter
# ---------------------------------------------------------------------------

def is_ledger_eligible(row: Mapping) -> bool:
    """Only a field the engine did not carry (absent from the target) is an
    engine gap. Order, writing-system, wrong-value and shape findings are never
    ledger-covered: covering them would mask real defects (e.g. #305)."""
    if row.get("subtype") == SUB_ABSENT:
        return True
    return (row.get("kind") == RULE_LINK
            and row.get("target_value") in (None, "", [], {}, ()))


# ---------------------------------------------------------------------------
# the accessor-name -> reader-name normalizer (isolated; small on purpose)
# ---------------------------------------------------------------------------

_ACCESSOR_SUFFIX = re.compile(r"^(?P<bare>[A-Za-z][A-Za-z0-9_]*[a-z0-9])(?:OA|OS|OC|RA|RS|RC)$")
#: Drop field_name values that are operation labels, not LCM fields. They can
#: never join a field finding by name (measured: ``verdict``, 146 drops).
SYNTHETIC_DROP_FIELDS = frozenset({
    "verdict", "Create", "AppendSentence", "create_in_target",
    "activate_in_target", "filename",
})
_PLAIN_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def normalize_field_name(name) -> Optional[str]:
    """Engine drop ``field_name`` (LCM accessor spelling, ``TypeRA``) -> the
    reader's ``GetFieldName`` spelling (``Type``). ``Form`` -> ``Form``.

    Returns None for a form that cannot be joined by name: synthetic operation
    labels, dotted/slashed/prose paths, empty values. A None result is NEVER
    "no drop record" -- the join falls back to the owner guid alone.
    """
    if not isinstance(name, str):
        return None
    s = name.strip()
    if not s or s in SYNTHETIC_DROP_FIELDS or not _PLAIN_NAME.match(s):
        return None
    m = _ACCESSOR_SUFFIX.match(s)
    return m.group("bare") if m else s


def _reader_key(name) -> str:
    """The reader side may be bare or (rarely) suffixed; compare normalized."""
    return normalize_field_name(name) or str(name)


# ---------------------------------------------------------------------------
# entries and loader
# ---------------------------------------------------------------------------

_WILDCARD_SEQ = ("*", ".+", ".?", "%")


def _refuse_wildcard(entry_id, what, value) -> None:
    if any(w in value for w in _WILDCARD_SEQ):
        raise LedgerInvalid(
            "[FR-194] entry %r %s %r carries wildcard intent -- exact match "
            "only, no pattern, prefix or naming heuristic" % (entry_id, what, value))
    if value != value.strip():
        raise LedgerInvalid(
            "[FR-194] entry %r %s %r has leading/trailing whitespace -- exact "
            "match only" % (entry_id, what, value))


@dataclass(frozen=True)
class LedgerEntry:
    id: str
    class_name: str
    field_name: str
    issue: str
    evidence: str
    projects: Optional[tuple] = None

    def in_scope(self, project: str) -> bool:
        return self.projects is None or project in self.projects

    @classmethod
    def from_json(cls, raw) -> "LedgerEntry":
        if not isinstance(raw, dict):
            raise LedgerInvalid("[FR-194] a ledger entry must be an object, got %r"
                                % type(raw).__name__)
        eid = raw.get("id", "<no id>")
        missing = [f for f in REQUIRED_FIELDS if f not in raw]
        if missing:
            raise LedgerInvalid("[FR-194] entry %r is missing required field(s) %r"
                                % (eid, missing))
        unknown = sorted(set(raw) - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS))
        if unknown:
            raise LedgerInvalid("[FR-194] entry %r has unknown field(s) %r" % (eid, unknown))
        for f in REQUIRED_FIELDS:
            v = raw[f]
            if not isinstance(v, str) or not v.strip():
                raise LedgerInvalid("[FR-194] entry %r field %r must be a non-empty "
                                    "string" % (eid, f))
        _refuse_wildcard(eid, "class", raw["class"])
        _refuse_wildcard(eid, "field", raw["field"])
        from .issue_state import parse_issue_ref  # noqa: PLC0415
        if parse_issue_ref(raw["issue"]) is None:
            raise LedgerInvalid("[FR-194] entry %r issue %r is not a parseable "
                                "issue reference" % (eid, raw["issue"]))
        projects = None
        if "projects" in raw:
            p = raw["projects"]
            if (isinstance(p, str) or not isinstance(p, Sequence) or not p
                    or not all(isinstance(x, str) and x for x in p)):
                raise LedgerInvalid("[FR-194] entry %r projects, when present, must "
                                    "be a non-empty list of exact project names" % (eid,))
            projects = tuple(p)
        return cls(id=raw["id"], class_name=raw["class"], field_name=raw["field"],
                   issue=raw["issue"], evidence=raw["evidence"], projects=projects)


def load_ledger(path: Optional[Path] = None, *,
                contracts_dir: Optional[Path] = None) -> tuple:
    """Read and validate the ledger. A missing/unparseable file or any bad
    entry RAISES; an empty ``entries`` list is legitimate ("unseeded")."""
    if path is None:
        base = DEFAULT_CONTRACTS_DIR if contracts_dir is None else Path(contracts_dir)
        path = base / LEDGER_NAME
    path = Path(path)
    if not path.exists():
        raise LedgerInvalid("[FR-194] the engine-gap ledger must be a git-tracked "
                            "file; %s does not exist" % path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise LedgerInvalid("[FR-194] %s is not valid JSON: %s" % (path, exc)) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
        raise LedgerInvalid("[FR-194] %s must be an object carrying an 'entries' list" % path)
    entries = tuple(LedgerEntry.from_json(e) for e in payload["entries"])
    seen: set = set()
    for e in entries:
        if e.id in seen:
            raise LedgerInvalid("[FR-194] ledger id %r is used twice -- ids are "
                                "stable and never reused" % (e.id,))
        seen.add(e.id)
    return entries


def verify_issues(entries: Sequence[LedgerEntry], project: str, *,
                  issue_checker: Optional[Callable] = None) -> list:
    """R6, fail-closed. Checks only IN-SCOPE entries; an empty (or fully
    out-of-scope) ledger makes NO call. Returns per-entry records; raises
    ``LedgerInvalid`` if any issue is closed OR unverifiable (distinct
    messages)."""
    in_scope = [e for e in entries if e.in_scope(project)]
    if not in_scope:
        return []
    if issue_checker is None:
        from .issue_state import check_issue  # noqa: PLC0415
        issue_checker = check_issue
    records, problems = [], []
    for e in in_scope:
        st = issue_checker(e.issue)
        records.append({"id": e.id, **st.as_dict()})
        if st.state == "closed":
            problems.append("entry %r: issue %s is CLOSED -- the gap it excuses is "
                            "no longer a known open gap (%s)" % (e.id, e.issue, st.detail))
        elif st.state != "open":
            problems.append("entry %r: issue %s is UNVERIFIABLE (not closed -- the "
                            "check could not complete; fail-closed): %s"
                            % (e.id, e.issue, st.detail))
    if problems:
        raise LedgerInvalid("[FR-119/R6] " + "; ".join(problems))
    return records


# ---------------------------------------------------------------------------
# the R5 join: raw drop records, normalized (owner_guid, field)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Drop:
    owner: str
    field_raw: str
    field_norm: Optional[str]
    reason: str


class DropJoinIndex:
    """The engine's raw drop records, indexed for the R5 join.

    Built from ``artifact.drops`` (``{"first"|"second": {"records": [...]}}``),
    NOT from ``DropRecord`` (no class, item-less drops skipped) -- an item-less
    drop is still a record of its owner. ``owner_kind`` is never trusted: it is
    not the LCM class (``MoForm`` for an ``MoAffixAllomorph``).
    """

    def __init__(self, records: Sequence[Mapping] = ()) -> None:
        self._by_owner: dict = {}
        for r in records:
            owner = str(r.get("owner_guid") or "").lower()
            if not owner:
                continue
            raw = r.get("field_name") or ""
            self._by_owner.setdefault(owner, []).append(
                _Drop(owner, str(raw), normalize_field_name(raw), str(r.get("reason") or "")))

    @classmethod
    def from_artifact_drops(cls, drops_block: Optional[Mapping]) -> "DropJoinIndex":
        recs: list = []
        for phase in ("first", "second"):
            recs.extend(((drops_block or {}).get(phase) or {}).get("records") or ())
        return cls(recs)

    def reasons_for(self, owner_guid, field_name) -> tuple:
        """``(reasons, basis)``; basis is ``"field"``, ``"owner-fallback"``
        (some drop on the owner has an un-normalizable field name, so it could
        be this field -- included so the signature check over-refuses rather
        than silently passes) or ``"none"``."""
        drops = self._by_owner.get(str(owner_guid or "").lower(), ())
        key = _reader_key(field_name)
        exact = [d.reason for d in drops if d.field_norm is not None and d.field_norm == key]
        fallback = [d.reason for d in drops if d.field_norm is None]
        reasons = tuple(dict.fromkeys(exact + fallback))
        if exact:
            return reasons, "field"
        return reasons, ("owner-fallback" if fallback else "none")


def compile_signatures(roster: Optional[Mapping]) -> tuple:
    """``((signature_id, compiled_pattern), ...)``, IGNORECASE as guards.py."""
    out = []
    for sig in ((roster or {}).get("signatures") or ()):
        pat = sig.get("pattern")
        if pat:
            out.append((sig.get("id"), re.compile(pat, re.IGNORECASE)))
    return tuple(out)


# ---------------------------------------------------------------------------
# the matcher
# ---------------------------------------------------------------------------

@dataclass
class LedgerMatch:
    entry: Optional[LedgerEntry] = None
    covered: bool = False
    refused: Optional[dict] = None
    no_drop_reason: bool = False
    joined_reasons: tuple = ()

    def as_marker(self) -> Optional[dict]:
        if self.entry is None:
            return None
        m = {"entry_id": self.entry.id, "consumed": self.covered,
             "no_drop_reason": self.no_drop_reason}
        if self.joined_reasons:
            m["joined_reasons"] = list(self.joined_reasons)
        if self.refused:
            m["refused"] = dict(self.refused)
        return m


@dataclass
class LedgerMatcher:
    """One per project run (counts live here, entries stay frozen)."""

    entries: tuple = ()
    project: str = ""
    drop_index: DropJoinIndex = field(default_factory=DropJoinIndex)
    signatures: tuple = ()
    matched: dict = field(default_factory=dict)
    consumed: dict = field(default_factory=dict)
    refusals: list = field(default_factory=list)
    no_reason_flags: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.entries = tuple(self.entries)
        self._by_key = {}
        for e in self.entries:
            if e.in_scope(self.project):
                self._by_key[(e.class_name, e.field_name)] = e

    @property
    def active(self) -> bool:
        return bool(self._by_key)

    def match(self, class_name: str, field_name: str, owner_guid: str) -> LedgerMatch:
        """Exact (class, field) only. The caller has already applied
        ``is_ledger_eligible``."""
        entry = self._by_key.get((class_name, field_name))
        if entry is None:
            return LedgerMatch()
        self.matched[entry.id] = self.matched.get(entry.id, 0) + 1
        reasons, basis = self.drop_index.reasons_for(owner_guid, field_name)
        for reason in reasons:
            for sig_id, pat in self.signatures:
                if pat.search(reason):
                    ref = {"entry_id": entry.id, "class": class_name,
                           "field": field_name, "guid": owner_guid,
                           "signature_id": sig_id, "reason": reason,
                           "join_basis": basis}
                    self.refusals.append(ref)
                    return LedgerMatch(entry=entry, covered=False, refused=ref,
                                       joined_reasons=reasons)
        no_reason = not reasons
        if no_reason:
            self.no_reason_flags[entry.id] = self.no_reason_flags.get(entry.id, 0) + 1
        self.consumed[entry.id] = self.consumed.get(entry.id, 0) + 1
        return LedgerMatch(entry=entry, covered=True, no_drop_reason=no_reason,
                           joined_reasons=reasons)

    # -- run-level results -------------------------------------------------

    def any_consumed(self) -> bool:
        return bool(self.consumed)

    def stale_ids(self) -> tuple:
        """In-scope entries with ZERO matches. A signature-refused match still
        counts as a match (the refusal is its own invalidation)."""
        return tuple(e.id for e in self._by_key.values() if not self.matched.get(e.id))

    #: P2(d): while the field plane did not run, every entry is trivially
    #: unmatched. That is an instrument failure, not a ledger fault, so the
    #: label must not read as plain "stale".
    STALE_LABEL = "stale: matched zero measured losses"
    STALE_NOT_EVALUATED_LABEL = "stale: not evaluated (field plane did not run)"

    def stale_label(self, field_plane_ran: bool = True) -> str:
        return self.STALE_LABEL if field_plane_ran else self.STALE_NOT_EVALUATED_LABEL

    def invalidations(self, field_plane_ran: bool = True) -> list:
        out = [{"entry_id": i, "why": self.stale_label(field_plane_ran)}
               for i in self.stale_ids()]
        out += [{"entry_id": r["entry_id"],
                 "why": "refused: drop reason matches engine-bug signature %s (FR-121)"
                        % r["signature_id"]} for r in self.refusals]
        return out

    def covered_by_class(self) -> Optional[dict]:
        """``{class: [field...]}`` of consumed entries; None only when the ledger
        has NO entries at all (census then keeps its 'unseeded' marker, R7). A
        ledger whose entries are all out of scope for this project, or none of
        them consumed, returns ``{}`` -- a measured empty, not "unseeded"."""
        if not self.entries:
            return None
        out: dict = {}
        for e in self._by_key.values():
            if self.consumed.get(e.id):
                out.setdefault(e.class_name, []).append(e.field_name)
        return {c: sorted(f) for c, f in sorted(out.items())}

    def as_dict(self, field_plane_ran: bool = True) -> dict:
        out = {
            "entries": len(self.entries),
            "in_scope": sorted(e.id for e in self._by_key.values()),
            "matched": dict(self.matched), "consumed": dict(self.consumed),
            "no_drop_reason": dict(self.no_reason_flags),
            "refusals": list(self.refusals), "stale": list(self.stale_ids()),
        }
        if not field_plane_ran:
            # Only added when the plane did not run, so a normal run's block is
            # byte-identical to before.
            out["field_plane_ran"] = False
            out["stale_label"] = self.stale_label(False)
        return out


def finalize_verdict(verdict: str, ledger: Optional[LedgerMatcher], *,
                     field_plane_ran: bool = True) -> str:
    """Stale/refused entries invalidate the run AFTER the guard verdict:
    ``most_severe([v, "ALLOWLIST_INVALID"])`` -- no new token, no new guard.
    The stale rule is applied only when the field plane actually ran (a dead
    field plane is VACUOUS, not an invalid ledger)."""
    from .verdict import most_severe  # noqa: PLC0415
    if ledger is None:
        return verdict
    bad = bool(ledger.refusals) or (field_plane_ran and bool(ledger.stale_ids()))
    return most_severe([verdict, "ALLOWLIST_INVALID"]) if bad else verdict
