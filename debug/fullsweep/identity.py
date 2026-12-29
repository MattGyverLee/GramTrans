"""Feature 035 -- IDENTITY RULES (T028 of specs/035-fullsweep-fidelity/tasks.md
Phase 4 / US1).

Source: spec.md FR-183..FR-187, contracts/natural-key-identity-roster.json.

Four rules that a naive comparator gets wrong, each in its own section below:

  * FR-183 -- TOOL-OWNED IDENTITY. The target-side object that records the
    transfer tool's OWN act is pinned to a fixed, tool-owned, well-known
    constant. Never derived from a source value; never exempted from
    measurement; exactly one instance expected per target, and a second is a
    NO-EXTRA failure that is never allowlistable.
  * FR-184 -- EVALUATION STATE, NOT AGENT IDENTITY. Human approval is
    compared as a tri-state, never in whole or in part by the identity of the
    object that recorded it. 219 human-approved analyses were once silently
    dropped by a comparator that conflated the two.
  * FR-185/FR-186 -- NATURAL-KEY IDENTITY, admitted only by enumeration on the
    tracked roster, with identity authoritative and the natural key strictly a
    fallback.
  * FR-187 -- IDENTITY-SUBSTITUTION, a first-class accounting outcome with a
    durable per-run remap record, counted per class, never silent and never
    collapsed into "already present".

This module MEASURES. It does not change engine behaviour: feature 035 is a
fidelity sweep, and an instrument that edits the thing it measures cannot
report on it. Where the engine's current construction does not satisfy a rule
here, that is recorded as a finding (see ``ENGINE_CONFORMANCE_FINDINGS``), not
silently corrected.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .moves import HarnessError

_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONTRACTS_DIR = _ROOT / "specs" / "035-fullsweep-fidelity" / "contracts"

NATURAL_KEY_ROSTER_NAME = "natural-key-identity-roster.json"


# ===========================================================================
# FR-183 -- tool-owned identity
# ===========================================================================

#: The URL the well-known constant is derived from. Recorded so the constant
#: is AUDITABLE rather than arbitrary: anyone can recompute it (see
#: ``derive_tool_owned_guid``) and get the same answer forever.
TOOL_OWNED_GUID_NAMESPACE_URL = "https://github.com/MattGyverLee/GramTrans#transfer-agent"

#: FR-183: fixed, tool-owned, well-known. UUIDv5 over the URL above, so it is
#: reproducible from a published recipe and cannot drift.
TOOL_OWNED_AGENT_GUID = "28f8fffb-8d08-54cb-aa9b-2b593163fcc2"

#: The deliberate choice reviews/cycle5-domain-identity.md section 1 asked for
#: ("either is defensible domain-wise, but this should be a deliberate choice,
#: not accidental"), recorded here as the decision plus its reasons.
TOOL_OWNED_GUID_DECISION = {
    "chosen": "a GramTrans-specific well-known constant",
    "rejected": "the FieldWorks template's built-in human-agent GUID",
    "because": [
        "A template GUID is not FIXED in the sense FR-183 requires -- it is a "
        "property of whichever FieldWorks version produced the target, so "
        "pinning to it would make the constant vary with the target's origin.",
        "Reusing the template's built-in agent identity would conflate "
        "GramTrans's own act with FLEx's default human agent, so the "
        "measurement could no longer tell 'the tool recorded this' from 'the "
        "platform shipped this', which is precisely the distinction FR-183 "
        "exists to keep measurable.",
        "A tool-owned constant is derivable from a published recipe "
        "(derive_tool_owned_guid), so it is auditable rather than magic.",
    ],
}

#: FR-183 applies to a class whose target-side object records the transfer
#: tool's own act rather than reproducing any source object.
TOOL_OWNED_IDENTITY_CLASSES: dict[str, dict] = {
    "CmAgent": {
        "records": "the transfer tool's own evaluation act",
        "expected_instances_per_target": 1,
        "pinned_guid": TOOL_OWNED_AGENT_GUID,
        "engine_name": "GramTrans",
    },
}


def derive_tool_owned_guid(namespace_url: str = TOOL_OWNED_GUID_NAMESPACE_URL) -> str:
    """The published recipe for ``TOOL_OWNED_AGENT_GUID``. Kept as code so the
    constant can be re-derived and checked, never merely asserted."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, namespace_url))


def verify_tool_owned_guid_derivation() -> None:
    """Fail loudly if the recorded constant and its recipe ever disagree."""
    derived = derive_tool_owned_guid()
    if derived != TOOL_OWNED_AGENT_GUID:
        raise HarnessError(
            "[FR-183] TOOL_OWNED_AGENT_GUID (%s) does not match its published "
            "derivation from %s (%s) -- one of the two was edited without the "
            "other" % (TOOL_OWNED_AGENT_GUID, TOOL_OWNED_GUID_NAMESPACE_URL, derived)
        )


def is_tool_owned_class(class_name: str) -> bool:
    return class_name in TOOL_OWNED_IDENTITY_CLASSES


def assert_identity_not_derived_from_source(
    class_name: str, target_guid: str, source_guids,
) -> None:
    """FR-183: the identity MUST NOT be derived from any source value under
    any circumstance. Propagating a source object's identity onto such an
    object is a fidelity VIOLATION, not fidelity -- it asserts that another
    project's own evaluator approved data now present in this target."""
    if not is_tool_owned_class(class_name):
        return
    if target_guid in set(source_guids or ()):
        raise HarnessError(
            "[FR-183] the tool-owned-identity object for class %r carries "
            "identity %s, which is one of the SOURCE project's own identifiers "
            "-- a tool-owned identity must never be derived from a source value"
            % (class_name, target_guid)
        )


@dataclass(frozen=True)
class ToolOwnedIdentityOutcome:
    """The measured state of a tool-owned-identity class in one target."""
    class_name: str
    observed_guids: tuple[str, ...]
    expected_guid: str
    outcome: str          # "pinned" | "absent" | "unpinned" | "duplicated"
    no_extra_failure: bool
    allowlistable: bool
    message: str

    def as_dict(self) -> dict:
        return {
            "class": self.class_name, "observed_guids": list(self.observed_guids),
            "expected_guid": self.expected_guid, "outcome": self.outcome,
            "no_extra_failure": self.no_extra_failure,
            "allowlistable": self.allowlistable, "message": self.message,
        }


def classify_tool_owned_instances(class_name: str, observed_guids) -> ToolOwnedIdentityOutcome:
    """FR-183 + FR-102: measure a tool-owned-identity class against its pinned
    constant.

    Exactly one instance is expected per target. A second instance, UNDER ANY
    IDENTITY, is a NO-EXTRA failure and is NEVER allowlistable on the grounds
    that the object records the tool's own act -- more than one such object is
    never expected however an allowlist entry is written.

    The zero and one-but-unpinned cases are reported distinctly rather than
    folded together, because they mean different things: nothing recorded the
    act at all, versus something recorded it under an identity the tool does
    not own.
    """
    if not is_tool_owned_class(class_name):
        raise HarnessError(
            "[FR-183] classify_tool_owned_instances called for class %r, which "
            "is not a tool-owned-identity class (%r)"
            % (class_name, sorted(TOOL_OWNED_IDENTITY_CLASSES))
        )
    expected = TOOL_OWNED_IDENTITY_CLASSES[class_name]["pinned_guid"]
    guids = tuple(observed_guids or ())

    if len(guids) > 1:
        return ToolOwnedIdentityOutcome(
            class_name=class_name, observed_guids=guids, expected_guid=expected,
            outcome="duplicated", no_extra_failure=True, allowlistable=False,
            message=(
                "[FR-102/FR-183] %d instances of tool-owned-identity class %r "
                "found; exactly one is expected per target. This is an "
                "unexplained-loss failure under NO-EXTRA and MUST NEVER be "
                "allowlisted as an expected target-native addition -- provenance "
                "is now split across instances that should have been one."
                % (len(guids), class_name)
            ),
        )
    if not guids:
        return ToolOwnedIdentityOutcome(
            class_name=class_name, observed_guids=(), expected_guid=expected,
            outcome="absent", no_extra_failure=False, allowlistable=False,
            message=(
                "[FR-183] no instance of tool-owned-identity class %r in the "
                "target: nothing recorded the tool's own act. Distinct from an "
                "instance under the wrong identity -- reported separately, never "
                "folded into it." % (class_name,)
            ),
        )
    only = guids[0]
    if only == expected:
        return ToolOwnedIdentityOutcome(
            class_name=class_name, observed_guids=guids, expected_guid=expected,
            outcome="pinned", no_extra_failure=False, allowlistable=False,
            message="[FR-183] exactly one instance, carrying the pinned tool-owned identity.",
        )
    return ToolOwnedIdentityOutcome(
        class_name=class_name, observed_guids=guids, expected_guid=expected,
        outcome="unpinned", no_extra_failure=False, allowlistable=False,
        message=(
            "[FR-183] exactly one instance of %r, but under identity %s rather "
            "than the pinned tool-owned constant %s. FR-183 requires the "
            "identity be MEASURED against that constant rather than exempted "
            "from measurement, so this is reported, not passed over."
            % (class_name, only, expected)
        ),
    )


#: Where the engine as currently written does not satisfy a rule in this
#: module. Recorded rather than corrected: 035 measures, it does not edit the
#: engine. Each finding is what the sweep should EXPECT to observe, so a
#: surprising absence is as interesting as a hit.
ENGINE_CONFORMANCE_FINDINGS: tuple[dict, ...] = (
    {
        "id": "T028-F1",
        "rule": "FR-183",
        "site": "src/gramtrans/Lib/wordforms.py:plan_agent / apply_agent",
        "observed": (
            "plan_agent prefers whatever human agent the target already has "
            "(existing = agents[0]) and otherwise creates one BY NAME "
            "(_AGENT_NAME = 'GramTrans'). No fixed, tool-owned identity "
            "constant is used anywhere."
        ),
        "why_it_matters": (
            "FR-183 names this exact hazard: 'a name-based lookup used to avoid "
            "that collision can itself miss an existing instance and silently "
            "create a duplicate, splitting provenance across two instances that "
            "should have been one.' Taking agents[0] also means the identity "
            "recorded for the tool's act varies with whatever the target "
            "happened to contain first."
        ),
        "sweep_expectation": (
            "classify_tool_owned_instances will report 'unpinned' on a target "
            "whose agent came from the template, and 'duplicated' -- a NO-EXTRA "
            "failure -- on any target where the name-based path minted a second "
            "agent. Both are measurements of the engine as it stands, not "
            "defects in this module."
        ),
    },
)


# ===========================================================================
# FR-184 -- evaluation state, not agent identity
# ===========================================================================

#: The tri-state FR-184 requires. "parser-only" means no human evaluation is
#: recorded -- distinct from an evaluation recording disapproval.
EVAL_STATE_APPROVED = "approved"
EVAL_STATE_DISAPPROVED = "disapproved"
EVAL_STATE_PARSER_ONLY = "parser-only"

EVALUATION_STATES: tuple[str, ...] = (
    EVAL_STATE_APPROVED, EVAL_STATE_DISAPPROVED, EVAL_STATE_PARSER_ONLY,
)


class EvaluationIdentityConflation(HarnessError):
    """Raised when a caller tries to compare human-approval state using the
    identity of the object that recorded it. A distinct exception type so the
    regression that once dropped 219 human-approved analyses is caught by
    CODE at the call site, not by reading a message (FR-176)."""


def evaluation_state(approves: Optional[bool], has_human_evaluation: bool) -> str:
    """Derive FR-184's tri-state.

    ``has_human_evaluation`` False -> parser-only, REGARDLESS of ``approves``:
    the absence of a human opinion is its own state, never a disapproval.
    """
    if not has_human_evaluation:
        return EVAL_STATE_PARSER_ONLY
    return EVAL_STATE_APPROVED if approves else EVAL_STATE_DISAPPROVED


def compare_evaluation_state(source_state: str, target_state: str) -> bool:
    """FR-184: compare BY STATE. Load-bearing history -- 219 human-approved
    analyses were once silently dropped by a comparator that treated a
    locally-created evaluator in the target as a mismatch against the source's
    own locally-created evaluator even though the recorded state agreed."""
    for name, value in (("source_state", source_state), ("target_state", target_state)):
        if value not in EVALUATION_STATES:
            raise HarnessError(
                "[FR-184] %s=%r is not one of the three evaluation states %r"
                % (name, value, EVALUATION_STATES)
            )
    return source_state == target_state


def assert_no_agent_identity_in_evaluation_comparison(keys) -> None:
    """FR-184: the comparison must never be made, in whole or in part, by the
    identity of the tool-owned object that recorded the evaluation. Called with
    whatever field names a comparison is about to use; refuses agent-identity
    fields outright rather than trusting each caller to remember."""
    banned_substrings = ("agent", "evaluator", "approvedby", "approved_by")
    offending = []
    for key in keys or ():
        flat = str(key).replace("-", "").replace("_", "").lower()
        if any(b.replace("_", "") in flat for b in banned_substrings):
            if "guid" in flat or "hvo" in flat or "id" in flat or "ra" in flat:
                offending.append(str(key))
    if offending:
        raise EvaluationIdentityConflation(
            "[FR-184] refusing to compare human-approval state using "
            "agent-identity field(s) %r -- evaluation STATE is the basis; who "
            "performed the act is not. This is the conflation that silently "
            "dropped 219 human-approved analyses." % (sorted(offending),)
        )


# ===========================================================================
# FR-185 / FR-186 -- the natural-key basis and identity-first ordering
# ===========================================================================

class NaturalKeyBasisError(HarnessError):
    """FR-185: firing the natural-key basis for a class NOT enumerated on the
    Natural-Key Identity Roster is a harness error naming the class -- on the
    same terms FR-090 sets for RESOLVED-BY-EQUIVALENCE."""


class AmbiguousNaturalKey(HarnessError):
    """A natural-key fallback that resolved to more than one candidate. For a
    roster class whose key is not unique by construction (see the roster's
    ``key_unique_by_construction``), an ambiguous key MUST be a harness error
    naming the class, never a silent pick -- FR-187's remap record cannot
    honestly be written for an object whose correspondence is ambiguous."""


#: FR-186: the two possible orderings, recorded so the artifact can state
#: which one a run actually used.
ORDERING_IDENTITY_FIRST = "identity-first"
ORDERING_NATURAL_KEY_FIRST = "natural-key-first"


@dataclass(frozen=True)
class RosterEntry:
    class_name: str
    natural_key: str
    key_unique_by_construction: bool
    on_ambiguous_key: str
    reason: str


class NaturalKeyRoster:
    """The tracked roster (contracts/natural-key-identity-roster.json) loaded
    as the ONLY admission mechanism for FR-185's basis."""

    def __init__(self, entries: dict[str, RosterEntry], excluded: tuple[str, ...] = ()):
        self._entries = entries
        self._excluded = tuple(excluded)

    @classmethod
    def load(cls, contracts_dir: Optional[Path] = None) -> "NaturalKeyRoster":
        path = Path(contracts_dir or DEFAULT_CONTRACTS_DIR) / NATURAL_KEY_ROSTER_NAME
        if not path.is_file():
            raise HarnessError(
                "[FR-185] the Natural-Key Identity Roster is missing at %s. The "
                "basis is admitted ONLY by enumeration on this roster, so a "
                "missing roster cannot be treated as an empty one -- that would "
                "silently convert every legitimate natural-key match into a "
                "harness error." % (path,)
            )
        doc = json.loads(path.read_text(encoding="utf-8"))
        entries: dict[str, RosterEntry] = {}
        for raw in doc.get("entries", ()):
            missing = [k for k in ("class", "natural_key", "reason") if not raw.get(k)]
            if missing:
                raise HarnessError(
                    "[FR-185] roster entry %r is missing required field(s) %r"
                    % (raw.get("class"), missing)
                )
            name = raw["class"]
            entries[name] = RosterEntry(
                class_name=name,
                natural_key=raw["natural_key"],
                key_unique_by_construction=bool(raw.get("key_unique_by_construction", False)),
                on_ambiguous_key=raw.get("on_ambiguous_key", "harness_error"),
                reason=raw["reason"],
            )
        if not entries:
            raise HarnessError(
                "[FR-185] the Natural-Key Identity Roster at %s enumerates NO "
                "classes. An empty roster is not a valid state: FR-185 requires "
                "the wordform class be enumerated on its (writing system, form) "
                "key precisely because 'omitting it from the roster would make "
                "this basis's own harness error fire on correct behaviour'. "
                "Loading an empty roster would therefore convert every "
                "legitimate wordform reuse into a harness error -- silently, and "
                "at scale. The likeliest cause is reading the schema_version-1 "
                "scaffold instead of the populated roster: spec artifacts are "
                "committed to main, so a feature worktree can hold a stale copy. "
                "Pass --contracts-dir at a tree carrying the populated roster."
                % (path,)
            )
        excluded = tuple(e.get("class", "") for e in doc.get("deliberately_excluded", ()))
        return cls(entries, excluded)

    def admits(self, class_name: str) -> bool:
        return class_name in self._entries

    def entry(self, class_name: str) -> RosterEntry:
        if class_name not in self._entries:
            raise NaturalKeyBasisError(
                "[FR-185] the natural-key identity basis fired for class %r, "
                "which is NOT enumerated on the Natural-Key Identity Roster "
                "(admitted: %r; deliberately excluded: %r). This is a harness "
                "error naming the class, never a fallback."
                % (class_name, sorted(self._entries), list(self._excluded))
            )
        return self._entries[class_name]

    @property
    def classes(self) -> tuple[str, ...]:
        return tuple(sorted(self._entries))

    @property
    def deliberately_excluded(self) -> tuple[str, ...]:
        return self._excluded


@dataclass
class IdentityRemapRecord:
    """FR-187: the durable, per-run record naming, for every object matched by
    natural key rather than by identity, the target object it was matched to --
    'sufficient for the link-classification' to proceed through it instead of
    re-guessing the correspondence.

    The comparator MUST read correspondences from here and MUST NOT infer or
    re-guess them (FR-185's roster note, FR-186).
    """
    roster: NaturalKeyRoster
    ordering: str = ORDERING_IDENTITY_FIRST
    #: class -> [ {source_guid, target_guid, natural_key, key_value} ]
    substitutions: dict = field(default_factory=dict)
    #: FR-186's aggregated warning: counted, reported ONCE per run.
    ordering_disagreements: list = field(default_factory=list)
    #: T077: the roster classes this record was BUILT for -- the ones whose
    #: natural key the run actually computed. ``None`` = every roster class
    #: (a hand-built record). A roster class outside this set has NO statement
    #: in the record, which is not the same as "no match": consumers keep
    #: refusing it (FR-085) instead of reading the empty entry as a mismatch.
    covered_classes: Optional[frozenset] = None

    def covers(self, class_name: str) -> bool:
        if not self.roster.admits(class_name):
            return False
        return self.covered_classes is None or class_name in self.covered_classes

    def record_substitution(
        self, class_name: str, source_guid: str, target_guid: str, key_value,
    ) -> None:
        """Idempotent for the SAME pair (two writers -- the builder and the
        object-plane walk -- may both record it); a CONFLICTING target for a
        source already recorded is an ambiguous correspondence and raises."""
        entry = self.roster.entry(class_name)  # raises for a non-roster class
        existing = self.target_for(class_name, source_guid)
        if existing is not None:
            if existing == target_guid:
                return
            raise AmbiguousNaturalKey(
                "[FR-187] class %r source %s is already recorded as matched to "
                "%s; a second match to %s would make the remap record "
                "ambiguous" % (class_name, source_guid, existing, target_guid))
        self.substitutions.setdefault(class_name, []).append({
            "source_guid": source_guid, "target_guid": target_guid,
            "natural_key": entry.natural_key, "key_value": key_value,
        })

    def target_for(self, class_name: str, source_guid: str) -> Optional[str]:
        """The lookup the comparator uses instead of re-guessing (FR-185)."""
        for rec in self.substitutions.get(class_name, ()):
            if rec["source_guid"] == source_guid:
                return rec["target_guid"]
        return None

    def target_for_referent(self, source_guid: str) -> Optional[str]:
        """The recorded target for a source GUID, whatever its class. A link's
        REFERENT is generally of another class than the object holding the
        link, and GUIDs are unique across classes, so this is still a lookup
        in the record -- never a guess."""
        for recs in self.substitutions.values():
            for rec in recs:
                if rec["source_guid"] == source_guid:
                    return rec["target_guid"]
        return None

    def source_for(self, class_name: str, target_guid: str) -> Optional[str]:
        """The reverse lookup (FR-102's walk): which source object, if any,
        this target object was matched to by natural key."""
        for rec in self.substitutions.get(class_name, ()):
            if rec["target_guid"] == target_guid:
                return rec["source_guid"]
        return None

    def counts_by_class(self) -> dict[str, int]:
        """FR-187: per class, how many objects were matched this way, with a
        per-run total available from the caller by summing."""
        return {cls: len(recs) for cls, recs in sorted(self.substitutions.items())}

    def total(self) -> int:
        return sum(len(r) for r in self.substitutions.values())

    def note_ordering_disagreement(self, class_name: str, identity_reading, natural_key_reading) -> None:
        """FR-186: where a target predates identity preservation for a roster
        class and its recorded state would be READ DIFFERENTLY depending on
        which rule is applied, the run reports an aggregated warning."""
        self.ordering_disagreements.append({
            "class": class_name,
            "identity_reading": identity_reading,
            "natural_key_reading": natural_key_reading,
        })

    def ordering_warning(self) -> Optional[str]:
        """FR-186: silent at zero occurrences; EXACTLY ONE warning per run,
        naming BOTH readings, when at least one occurrence exists."""
        if not self.ordering_disagreements:
            return None
        classes = sorted({d["class"] for d in self.ordering_disagreements})
        first = self.ordering_disagreements[0]
        return (
            "[FR-186] %d object(s) across class(es) %r would be read differently "
            "depending on whether identity or the natural key is applied first. "
            "Both readings, for the first occurrence: identity=%r, "
            "natural_key=%r. This run used ordering %r."
            % (len(self.ordering_disagreements), classes,
               first["identity_reading"], first["natural_key_reading"], self.ordering)
        )

    def as_dict(self) -> dict:
        """The artifact's shape. FR-186 requires the ordering basis actually
        used be a recorded field, because it changes what a clean measurement
        means for the affected classes."""
        return {
            "ordering_basis_used": self.ordering,
            "covered_classes": (None if self.covered_classes is None
                                else sorted(self.covered_classes)),
            "identity_substitution_counts_by_class": self.counts_by_class(),
            "identity_substitution_total": self.total(),
            "substitutions": {k: list(v) for k, v in sorted(self.substitutions.items())},
            "ordering_disagreement_count": len(self.ordering_disagreements),
            "ordering_warning": self.ordering_warning(),
        }


@dataclass(frozen=True)
class MatchResult:
    """How one source object was matched, and on which basis."""
    source_guid: str
    target_guid: Optional[str]
    basis: str            # "identity" | "natural-key" | "unmatched"
    class_name: str = ""

    @property
    def is_substitution(self) -> bool:
        return self.basis == "natural-key"


def resolve_match(
    class_name: str,
    source_guid: str,
    identity_lookup: Callable[[str], Optional[str]],
    natural_key_lookup: Optional[Callable[[], list]] = None,
    *,
    remap: Optional[IdentityRemapRecord] = None,
    key_value=None,
) -> MatchResult:
    """FR-186: identity-first ordering, for real.

    ``identity_lookup(source_guid)`` returns the target identifier if identity
    resolves, else None. ``natural_key_lookup()`` returns the list of candidate
    target identifiers the natural key matches -- a LIST, not a single value,
    so ambiguity is representable and therefore checkable.

    Identity is authoritative. The natural key is consulted ONLY when identity
    does not resolve -- never the reverse. When the natural key is consulted
    for a class whose key is not unique by construction and it returns more
    than one candidate, that is a harness error, not a pick.
    """
    roster = remap.roster if remap is not None else None

    resolved = identity_lookup(source_guid)
    if resolved is not None:
        return MatchResult(source_guid=source_guid, target_guid=resolved,
                           basis="identity", class_name=class_name)

    if natural_key_lookup is None:
        return MatchResult(source_guid=source_guid, target_guid=None,
                           basis="unmatched", class_name=class_name)

    # Consulting the natural key at all is what FR-185 gates on the roster.
    if roster is None:
        raise NaturalKeyBasisError(
            "[FR-185] the natural-key basis was consulted for class %r without a "
            "roster to admit it. Admission is BY ENUMERATION only, so there is "
            "no roster-free path to this basis." % (class_name,)
        )
    entry = roster.entry(class_name)  # raises NaturalKeyBasisError off-roster

    candidates = list(natural_key_lookup() or ())
    if not candidates:
        return MatchResult(source_guid=source_guid, target_guid=None,
                           basis="unmatched", class_name=class_name)
    if len(candidates) > 1:
        raise AmbiguousNaturalKey(
            "[FR-185/FR-187] the natural key %s for class %r resolved to %d "
            "candidate targets (%r) for source %s. key_unique_by_construction=%s "
            "for this class, and an ambiguous key must be a harness error naming "
            "the class -- never a pick, because a remap record cannot honestly "
            "be written for an ambiguous correspondence."
            % (entry.natural_key, class_name, len(candidates), candidates,
               source_guid, entry.key_unique_by_construction)
        )

    target = candidates[0]
    if remap is not None:
        remap.record_substitution(class_name, source_guid, target, key_value)
    return MatchResult(source_guid=source_guid, target_guid=target,
                       basis="natural-key", class_name=class_name)


def assert_substitution_admissible(class_name: str, roster: NaturalKeyRoster) -> None:
    """FR-187: IDENTITY-SUBSTITUTION is admissible ONLY for a class enumerated
    on the roster; firing for anything else is a harness error, never a quiet
    reclassification."""
    roster.entry(class_name)


# ===========================================================================
# T077 -- BUILDING THE RECORD from the roster keys, over both sides' reads
# ===========================================================================
# The record is produced ONCE per run, from each side's field-plane census
# (``values[class][guid] -> {field: value}``) and owner index, before either
# plane consumes it. Every key is a natural key built from natural keys -- an
# entry's parent and index are named by THEIR keys, never by GUID -- so the
# key reads the same in both projects whether or not a container kept its
# identity. There is no GUID or structural fallback: an object whose key
# cannot be built has no key and is not matched.

#: The roster classes whose key this module knows how to build. A roster class
#: not listed keeps the FR-085 refusal (``IdentityRemapRecord.covers``).
REMAP_KEYED_CLASSES: tuple = (
    "ReversalIndex", "ReversalIndexEntry", "LexEntryInflType", "StStyle")

#: LexEntryInflType's key is scoped to this owning field of the LexDb (the
#: variant-entry-types list) and, below the list, to possibilities nested
#: through these owning fields.
_VARIANT_TYPES_LIST_FIELD = "VariantEntryTypes"
_POSSIBILITY_NESTING_FIELDS = frozenset({"Possibilities", "SubPossibilities"})


@dataclass
class RemapSide:
    """One project's inputs to the key builder. Plain data, so a hermetic test
    can hand-build it."""
    values: dict                       # class -> guid -> {field: value}
    owner_index: dict                  # guid -> {"class", "owner", "field", ...}
    handle_to_tag: dict = field(default_factory=dict)
    default_analysis: str = ""

    @classmethod
    def from_field_plane_side(cls, side) -> "RemapSide":
        census = getattr(side, "census", None)
        return cls(
            values=dict(getattr(census, "values", None) or {}),
            owner_index=dict(getattr(side, "owner_index", None) or {}),
            handle_to_tag=dict(getattr(side, "handle_to_tag", None) or {}),
            default_analysis=str(getattr(side, "default_analysis", "") or ""),
        )

    def alt(self, value, tag: str) -> Optional[str]:
        """The alternative of a multistring in writing system ``tag`` (keys
        may be tags or this project's handles). Empty -> None: an empty form
        is not a key."""
        if not tag or not isinstance(value, dict):
            return None
        for key, text in value.items():
            k = str(key)
            if k.isdigit():
                k = self.handle_to_tag.get(k, "")
            if k == tag:
                return str(text) if text else None
        return None


class _KeyBuilder:
    """Natural keys for one side, memoised (sub-entries recurse through their
    parents)."""

    def __init__(self, side: RemapSide):
        self.side = side
        self._memo: dict = {}

    def _obj(self, cls: str, guid: str) -> Optional[dict]:
        return (self.side.values.get(cls) or {}).get(guid)

    def key(self, cls: str, guid: str):
        mk = (cls, guid)
        if mk not in self._memo:
            self._memo[mk] = None          # cycle guard
            fn = {"ReversalIndex": self._ri, "ReversalIndexEntry": self._rie,
                  "LexEntryInflType": self._leit,
                  "StStyle": self._ststyle}.get(cls)
            self._memo[mk] = fn(guid) if fn else None
        return self._memo[mk]

    def _ri(self, guid):
        obj = self._obj("ReversalIndex", guid)
        ws = (obj or {}).get("WritingSystem")
        return ("ReversalIndex", str(ws)) if ws else None

    def _rie(self, guid):
        """(owning index, form in the index's WS, parent entry's key)."""
        obj = self._obj("ReversalIndexEntry", guid)
        owner = (self.side.owner_index.get(guid) or {}).get("owner")
        if obj is None or not owner:
            return None
        owner_cls = (self.side.owner_index.get(owner) or {}).get("class")
        if owner_cls == "ReversalIndex":
            parent_key = self.key("ReversalIndex", owner)
            ws = parent_key[1] if parent_key else None
        elif owner_cls == "ReversalIndexEntry":
            parent_key = self.key("ReversalIndexEntry", owner)
            ws = parent_key[1] if parent_key else None
        else:
            return None
        if parent_key is None:
            return None
        form = self.side.alt(obj.get("ReversalForm"), ws)
        if form is None:
            return None
        # (class, index WS, form, parent key) -- the WS is carried at [1] so a
        # sub-entry reads its index's WS from its parent's key.
        return ("ReversalIndexEntry", ws, form, parent_key)

    def _leit(self, guid):
        """(default analysis WS, exact Name, within variant-entry-types)."""
        entry = self.side.owner_index.get(guid) or {}
        if entry.get("class") != "LexEntryInflType":
            return None
        obj = self._obj("LexEntryInflType", guid)
        if obj is None:
            return None
        # Walk up through possibility nesting to the owning list; it must be
        # the LexDb's VariantEntryTypes list.
        cur, hops = guid, 0
        while hops < 64:
            here = self.side.owner_index.get(cur) or {}
            owner = here.get("owner")
            if not owner or here.get("field") not in _POSSIBILITY_NESTING_FIELDS:
                return None
            up = self.side.owner_index.get(owner) or {}
            if up.get("class") == "CmPossibilityList":
                if up.get("field") != _VARIANT_TYPES_LIST_FIELD:
                    return None
                break
            cur, hops = owner, hops + 1
        else:
            return None
        tag = self.side.default_analysis
        name = self.side.alt(obj.get("Name"), tag)
        return ("LexEntryInflType", tag, name) if name else None

    def _ststyle(self, guid):
        """(exact Name) -- #311: StStyle.Name is a plain Unicode string, not
        a multistring, so the field-plane value is the key itself. A
        non-string value (a reader shape this key does not understand) has
        no key and is never matched, rather than stringified into one."""
        obj = self._obj("StStyle", guid)
        name = (obj or {}).get("Name")
        return ("StStyle", name) if isinstance(name, str) and name else None


def build_identity_remap_record(
    roster: NaturalKeyRoster,
    source: RemapSide,
    target: RemapSide,
    *,
    classes: tuple = REMAP_KEYED_CLASSES,
) -> IdentityRemapRecord:
    """T077 / FR-187: match every source object of a keyed roster class whose
    IDENTITY does not resolve in the target, by its natural key, and record it.

    Identity first (FR-186): a source GUID present in the target is never
    re-matched, and a target object identity-claimed by a source object is
    never a candidate. ``on_ambiguous_key`` = harness_error, on BOTH sides:
    two target candidates, or a source key held by more than one source
    object, raises ``AmbiguousNaturalKey`` -- never a pick.
    """
    covered = frozenset(c for c in classes if roster.admits(c))
    record = IdentityRemapRecord(roster=roster, covered_classes=covered)
    src_keys, tgt_keys = _KeyBuilder(source), _KeyBuilder(target)

    for cls in sorted(covered):
        src_objs = source.values.get(cls) or {}
        tgt_objs = target.values.get(cls) or {}
        tgt_ids = set(tgt_objs)
        src_key_of = {g: src_keys.key(cls, g) for g in src_objs}
        src_count: dict = {}
        for k in src_key_of.values():
            if k is not None:
                src_count[k] = src_count.get(k, 0) + 1
        candidates_by_key: dict = {}
        for g in tgt_objs:
            if g in src_objs:          # identity-claimed: never a candidate
                continue
            k = tgt_keys.key(cls, g)
            if k is not None:
                candidates_by_key.setdefault(k, []).append(g)

        for g in sorted(src_objs):
            k = src_key_of[g]

            def nk_lookup(_k=k, _g=g):
                if _k is None:
                    return []
                if src_count.get(_k, 0) > 1:
                    raise AmbiguousNaturalKey(
                        "[FR-185/FR-187] the natural key %r of class %r is held "
                        "by %d SOURCE objects (one is %s), so no target can be "
                        "recorded as THE match for any of them"
                        % (_k, cls, src_count[_k], _g))
                return sorted(candidates_by_key.get(_k, ()))

            resolve_match(cls, g, lambda s, _t=tgt_ids: s if s in _t else None,
                          nk_lookup, remap=record, key_value=_printable_key(k))
    return record


def _printable_key(key):
    """A JSON-friendly rendering of a nested key tuple."""
    if isinstance(key, tuple):
        return [_printable_key(k) for k in key]
    return key


def remap_covers(remap_record, class_name: str) -> bool:
    """Does ``remap_record`` carry a statement about ``class_name``? A record
    without ``covers`` (a hand-built stand-in) covers everything."""
    if remap_record is None:
        return False
    fn = getattr(remap_record, "covers", None)
    return bool(fn(class_name)) if callable(fn) else True


# ===========================================================================
# T072 -- OWNER IDENTITY: is this owner the SAME object in both projects?
# ===========================================================================
# The derived ``OwnerPlacement`` key (``field_reader``) names an object's owner
# by GUID. Two projects routinely hold the same owner BY IDENTITY under two
# different GUIDs -- the LangProject, the LexDb it owns, the possibility lists
# hanging off them are minted per project -- so comparing the owner GUID
# verbatim reports every child of such an owner as re-parented. This section
# is the rule that answers the identity question instead.
#
# It reads a per-project OWNER INDEX: ``{guid: {"class", "owner", "field",
# "field_type"}}`` for every object of the project -- structure only (what an
# object is and where it hangs), never a stored payload field.

#: The bases an owner comparison can rest on. The first four are the identity
#: paths (the owner IS the same object); the last three are not.
OWNER_BASIS_IDENTITY = "identity"
OWNER_BASIS_SINGLETON = "singleton"
OWNER_BASIS_ATOMIC_CHAIN = "atomic-owning-chain"
OWNER_BASIS_NATURAL_KEY = "natural-key"
#: A genuinely different owner: the object was re-parented.
OWNER_BASIS_DIFFERENT = "different-owner"
#: The question could not be answered (an owner missing from its project's
#: index, no index at all, a cyclic or runaway chain). A FINDING, never equal.
OWNER_BASIS_UNRESOLVABLE = "unresolvable"
#: The rule declined to answer: neither a pass nor a finding.
OWNER_BASIS_REFUSED = "refused"

OWNER_BASES: tuple[str, ...] = (
    OWNER_BASIS_IDENTITY, OWNER_BASIS_SINGLETON, OWNER_BASIS_ATOMIC_CHAIN,
    OWNER_BASIS_NATURAL_KEY, OWNER_BASIS_DIFFERENT, OWNER_BASIS_UNRESOLVABLE,
    OWNER_BASIS_REFUSED,
)

#: Classes of which a project holds exactly ONE, unowned instance BY THE MODEL,
#: so that the instance in one project is the instance in the other whatever
#: its GUID. Closed and explicit: a class is a singleton because it is
#: enumerated here, never because a project happens to hold one of it (one
#: custom possibility list per project is not thereby the same list).
SINGLETON_OWNER_CLASSES: frozenset = frozenset({"LangProject"})

#: The ``CellarPropertyType`` name of an atomic owning field: a slot that can
#: hold at most one object, so "the object in that slot of the same owner" is
#: one object. Collections and sequences hold many and identify nothing.
OWNING_ATOM_TYPE = "OwningAtom"

#: How far up an ownership chain the rule will climb. Measured LCM atomic
#: chains are a handful of levels; the cap exists so a corrupt or cyclic index
#: ends as ``unresolvable`` rather than as a hang.
OWNER_CHAIN_MAX_DEPTH = 64

#: Parallel to ``fieldplane.NOT_COMPARED_NO_REMAP_RECORD`` (the link rule's
#: refusal for the same cause).
OWNER_REFUSED_NO_REMAP_RECORD = (
    "[FR-085] the OWNER's class is on the natural-key identity roster, so "
    "whether two owners are the same object may be decided ONLY through the "
    "run's recorded identity-remap record -- and this run produced none. "
    "Identifier comparison and structural inference are both forbidden here, "
    "so the owner placement is left unclassified rather than guessed"
)


@dataclass(frozen=True)
class OwnerIdentity:
    """The answer to "are these two owners the same object?".

    ``same`` is three-valued on purpose: ``True`` (same, on ``basis``),
    ``False`` (a different owner, or an unresolvable one -- both findings) and
    ``None`` (REFUSED: no comparison was made, which is neither).
    """
    same: Optional[bool]
    basis: str
    reason: str = ""

    @property
    def refused(self) -> bool:
        return self.same is None

    def as_dict(self) -> dict:
        return {"same": self.same, "basis": self.basis, "reason": self.reason}


def _owner_key(guid) -> Optional[str]:
    """A GUID as every census in this feature spells it, or None for nothing."""
    return str(guid).lower() if guid else None


def _instances_of(index, class_name: str, cache: dict, side: str) -> int:
    """How many objects of *class_name* one side's owner index holds. Counted
    once per (side, class) and kept in the caller's memo."""
    key = ("#instances", side, class_name)
    hit = cache.get(key)
    if hit is None:
        hit = sum(1 for entry in index.values()
                  if (entry or {}).get("class") == class_name)
        cache[key] = hit
    return hit


def resolve_owner_identity(
    source_owner,
    target_owner,
    *,
    source_index,
    target_index,
    roster=None,
    remap_record=None,
    memo: Optional[dict] = None,
    indexes_complete: bool = True,
) -> OwnerIdentity:
    """Is the source object's owner the SAME object as the target object's?

    ``source_index`` / ``target_index`` are the two projects' owner indexes
    (``{guid: {"class", "owner", "field", "field_type"}}``), or None when the
    caller has none. ``roster`` is the natural-key identity roster (anything
    with ``admits(class)``) and ``remap_record`` the run's identity-remap
    record (anything with ``target_for(class, source_guid)``).

    The rules, in order -- the first that applies decides:

    1. GUIDs equal -> SAME, ``identity``. Identity is authoritative (FR-186),
       so this holds with no index at all and for a roster class.
    2. An owner absent from its project's index, or no index -> NOT same,
       ``unresolvable``. Unresolvable is a finding, never silently equal.
    3. The owners' classes differ -> NOT same.
    4. The class is on the natural-key roster -> ONLY the remap record may
       answer (FR-085): it names this target -> SAME, ``natural-key``; it does
       not -> NOT same; there is no record -> REFUSED. Nothing below is tried.
    5. The class is a declared singleton (``SINGLETON_OWNER_CLASSES``), each
       project holds exactly one instance of it and both are unowned -> SAME,
       ``singleton``. Any other count on either side -> NOT same.
    6. Both owners are themselves owned, in the same owning field, that field
       is ``OwningAtom`` on both sides, and THEIR owners are the same by this
       same rule (any basis) -> SAME, ``atomic-owning-chain``. A refusal up
       the chain is a refusal here; an unresolvable ancestor is unresolvable
       here. A cycle or a chain past ``OWNER_CHAIN_MAX_DEPTH`` is unresolvable.
    7. Anything else -> NOT same: a genuinely different owner.

    ``indexes_complete`` False says an object's owner could not be read and was
    left out of an index: the singleton count (rule 5) cannot then be trusted,
    so rule 5 answers ``unresolvable`` rather than risk a false singleton-equal.

    ``memo`` is an optional dict the caller keeps across calls MADE WITH THE
    SAME indexes, roster and remap record; it caches every pair on the chain
    (thousands of objects share one owner). Pass none and each call stands
    alone.
    """
    cache = memo if memo is not None else {}
    result, _stable = _resolve_owner_pair(
        _owner_key(source_owner), _owner_key(target_owner),
        source_index=source_index, target_index=target_index, roster=roster,
        remap_record=remap_record, cache=cache, active=set(), depth=0,
        indexes_complete=indexes_complete)
    return result


def _resolve_owner_pair(src, tgt, *, source_index, target_index, roster,
                        remap_record, cache, active, depth,
                        indexes_complete=True) -> tuple:
    """``(OwnerIdentity, stable)``. ``stable`` is False when the answer came
    from the cycle guard or the depth cap -- it then depends on where the walk
    STARTED, so it is returned but never cached."""
    def no(basis, reason):
        return OwnerIdentity(False, basis, reason)

    if src is None or tgt is None:
        return no(OWNER_BASIS_UNRESOLVABLE,
                  "an owner GUID is missing (source=%r, target=%r)"
                  % (src, tgt)), True
    if src == tgt:                                               # rule 1
        return OwnerIdentity(True, OWNER_BASIS_IDENTITY), True
    if source_index is None or target_index is None:             # rule 2
        return no(OWNER_BASIS_UNRESOLVABLE,
                  "the owner GUIDs differ and no owner index was supplied, so "
                  "whether they are the same object cannot be established"), True

    key = (src, tgt)
    hit = cache.get(key)
    if hit is not None:
        return hit, True
    if key in active:
        return no(OWNER_BASIS_UNRESOLVABLE,
                  "the ownership chain is cyclic at %s / %s" % key), False
    if depth >= OWNER_CHAIN_MAX_DEPTH:
        return no(OWNER_BASIS_UNRESOLVABLE,
                  "the ownership chain is deeper than %d levels"
                  % OWNER_CHAIN_MAX_DEPTH), False

    def done(result, stable=True):
        if stable:
            cache[key] = result
        return result, stable

    s = source_index.get(src)
    t = target_index.get(tgt)
    if s is None or t is None:                                   # rule 2
        missing = [side for side, entry in (("source", s), ("target", t))
                   if entry is None]
        return done(no(OWNER_BASIS_UNRESOLVABLE,
                       "the owner is absent from the %s project's owner index "
                       "(source owner %s, target owner %s)"
                       % (" and ".join(missing), src, tgt)))
    s_cls, t_cls = s.get("class"), t.get("class")
    if not s_cls or not t_cls:
        return done(no(OWNER_BASIS_UNRESOLVABLE,
                       "an owner's class is not recorded in the owner index"))
    if s_cls != t_cls:                                           # rule 3
        return done(no(OWNER_BASIS_DIFFERENT,
                       "the owners are of different classes (source %s, "
                       "target %s)" % (s_cls, t_cls)))

    admits = getattr(roster, "admits", None) if roster is not None else None
    if callable(admits) and admits(s_cls):                       # rule 4
        # T077: a record that does not COVER this class has no statement
        # about it -- refuse, exactly as with no record at all.
        if not remap_covers(remap_record, s_cls):
            return done(OwnerIdentity(None, OWNER_BASIS_REFUSED,
                                      OWNER_REFUSED_NO_REMAP_RECORD))
        lookup = getattr(remap_record, "target_for", None)
        expected = lookup(s_cls, src) if callable(lookup) else None
        if expected is not None and _owner_key(expected) == tgt:
            return done(OwnerIdentity(True, OWNER_BASIS_NATURAL_KEY))
        return done(no(OWNER_BASIS_DIFFERENT,
                       "the %s owners differ by GUID and the identity-remap "
                       "record %s" % (s_cls, (
                           "matches the source owner to %s instead" % expected
                           if expected is not None
                           else "holds no match for the source owner"))))

    s_owner, t_owner = _owner_key(s.get("owner")), _owner_key(t.get("owner"))
    if s_cls in SINGLETON_OWNER_CLASSES:                         # rule 5
        if not indexes_complete:
            return done(no(OWNER_BASIS_UNRESOLVABLE,
                           "%s is a singleton class but an owner index is "
                           "incomplete (an object's owner could not be read), "
                           "so the instance count cannot be trusted" % s_cls))
        n_src = _instances_of(source_index, s_cls, cache, "source")
        n_tgt = _instances_of(target_index, s_cls, cache, "target")
        if n_src != 1 or n_tgt != 1:
            return done(no(OWNER_BASIS_DIFFERENT,
                           "%s is a singleton class but the source project "
                           "holds %d and the target %d; exactly one each is "
                           "what makes them the same object"
                           % (s_cls, n_src, n_tgt)))
        if s_owner is None and t_owner is None:
            return done(OwnerIdentity(True, OWNER_BASIS_SINGLETON))

    if s_owner is None or t_owner is None:                       # rule 7
        if s_owner is None and t_owner is None:
            why = ("both %s owners are unowned, %s is not a singleton class, "
                   "and their GUIDs differ" % (s_cls, s_cls))
        else:
            why = ("the %s owner is itself owned in one project and unowned "
                   "in the other" % s_cls)
        return done(no(OWNER_BASIS_DIFFERENT, why))
    s_field, t_field = s.get("field"), t.get("field")
    if s_field != t_field:
        return done(no(OWNER_BASIS_DIFFERENT,
                       "the %s owners hang in different owning fields "
                       "(source %r, target %r)" % (s_cls, s_field, t_field)))
    s_type, t_type = s.get("field_type"), t.get("field_type")
    if s_type != OWNING_ATOM_TYPE or t_type != OWNING_ATOM_TYPE:
        return done(no(OWNER_BASIS_DIFFERENT,
                       "the %s owners have different GUIDs and hang in %r, "
                       "which is %s / %s rather than an atomic owning field, "
                       "so nothing but a GUID identifies one of its members"
                       % (s_cls, s_field, s_type, t_type)))

    active.add(key)                                              # rule 6
    try:
        up, stable = _resolve_owner_pair(
            s_owner, t_owner, source_index=source_index,
            target_index=target_index, roster=roster,
            remap_record=remap_record, cache=cache, active=active,
            depth=depth + 1, indexes_complete=indexes_complete)
    finally:
        active.discard(key)
    if up.same is True:
        return done(OwnerIdentity(True, OWNER_BASIS_ATOMIC_CHAIN), stable)
    if up.same is None:
        return done(OwnerIdentity(None, OWNER_BASIS_REFUSED, up.reason), stable)
    return done(no(up.basis,
                   "the %s owners hang in the atomic field %r, but of owners "
                   "that are not established as the same object: %s"
                   % (s_cls, s_field, up.reason)), stable)
