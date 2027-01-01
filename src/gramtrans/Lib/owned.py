"""Owned-object walk (feature 024, FR-009/FR-009a).

Contract: `specs/024-lexicon-reference-fidelity/contracts/owned-object-walk.md`.

This module owns the ``OWNED_OBJECT_MAP`` (data-model.md ``OwnedObjectSpec``
rows -- Sense.``ExamplesOS`` w/ example ``DoNotPublishInRC``/``PublishIn``,
Entry.``PronunciationsOS``, Entry.``EtymologyOS`` w/ ``LanguageRS``,
Sense.``SensesOS`` recursing into sub-senses) plus ``walk_owned_children``
(T028), the walk function that

NOTE (full-copy-engine-defects cycle, finding #3): there is NO
``LexExampleSentence.TranslationsOC`` row in this table. A prior cycle added
one, but it was redundant with -- and actively harmful alongside -- the
Examples-level sync: flexicon's ``ExampleOperations.GetSyncableProperties``/
``ApplySyncableProperties`` already owns ``TranslationsOC`` end-to-end (it is
part of the example's OWN syncable-properties surface, not a separate owned
child needing its own factory call here). Having a second row in this table
caused `walk_owned_children`'s unconditional recursion into every created
child (see this module's own note on that below) to re-match the row,
`ICmTranslationFactory.Create(...)` a SECOND, duplicate, near-empty
``ICmTranslation``, and then attempt a syncable-properties pass against a
``Translations`` namespace/attribute that does not exist on the live
``ExampleOperations`` surface, producing a false-positive "dropped" record
on top of the duplicate object. Do not re-add this row without a real gap in
the Examples-level sync to justify it. (A genuinely separate, still-open
gap: ``LexSense.ExtendedNoteOS`` has no flexicon ops surface of its own --
tracked as a follow-up, out of scope for this fix.)
reproduces a copied entry's/sense's owned children under the target, routing
every child reference field back through `Lib/references.py`'s resolver.

``reproduce_allomorph_hung_data`` (allomorph phonological environments, ad-hoc
prohibition rules, per-POS stem names -- US3 task T029) and its Preview twin
``plan_allomorph_hung_data_decisions`` are implemented in this module's own
"T029 (US3, FR-009a)" section, below ``OWNED_OBJECT_MAP``/``walk_owned_children``.

``walk_owned_children`` is wired into the live closure (T030, this cycle):
`Lib/categories.py._walk_lex_entry_closure` calls it from the ENTRY level
(``owning_fields={"PronunciationsOS", "EtymologyOS"}``) and again from the
SENSE level (unfiltered -- ``ExamplesOS`` + recursive sub-senses). See that
function's inline comments for why the entry-level call needs the
``owning_fields`` filter (a real ``ILexEntry`` also duck-types a
``SensesOS`` attribute -- its own top-level senses -- which would otherwise
double-process the senses the closure's own loop already creates). The
read-only Preview twin, ``plan_owned_object_decisions``, is wired the same
way into `Lib/categories.py._plan_entry_reference_decisions`. The allomorph
leg (``reproduce_allomorph_hung_data`` / ``plan_allomorph_hung_data_decisions``,
T029/T030) is wired into `Lib/categories.py._walk_entry_allomorphs` (Move) and
`_plan_entry_reference_decisions` (Preview) the same way. This module is
proven standalone by `tests/unit/test_owned_object_walk.py` and
`tests/unit/test_allomorph_hung_data.py`.
"""
from __future__ import annotations

import dataclasses
import logging

if __package__:
    from .models import (
        dropped_dedup_key as _dropped_dedup_key,
        DroppedItemRecord,
        GrammarCategory,
        OwnedCreateKind,
        OwnedObjectSpec,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecisionRecord,
        ReferenceFieldSpec,
        Skip,
        SkipReason,
    )
    from . import references as _references
    from .sync_props import read_syncable_props as _read_syncable_props
    from . import verified_write as _verified_write
else:
    from models import (  # type: ignore
        dropped_dedup_key as _dropped_dedup_key,
        DroppedItemRecord,
        GrammarCategory,
        OwnedCreateKind,
        OwnedObjectSpec,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecisionRecord,
        ReferenceFieldSpec,
        GrammarCategory,
        Skip,
        SkipReason,
    )
    import references as _references  # type: ignore
    from sync_props import read_syncable_props as _read_syncable_props  # type: ignore
    import verified_write as _verified_write  # type: ignore

_log = logging.getLogger("gramtrans.Lib.owned")


# ============================================================================
# OWNED_OBJECT_MAP (T027) -- data-model.md OwnedObjectSpec rows
# ============================================================================
#
# `factory` is the flexicon service-locator NAME (e.g. "ILexSenseFactory"),
# resolved to the real .NET interface type at call time via
# `_resolve_service_type` -- kept as a bare string here so this table stays
# pure data (no LCM types touched at import time), matching
# `references.REFERENCE_FIELD_MAP`'s "pure data" posture.
#
# `child_refs` for LexExampleSentence's own DoNotPublishInRC/PublishIn are
# NOT registered in `references.REFERENCE_FIELD_MAP` (that table only has the
# LexSense/LexEntry rows for those field names) -- new rows for them are
# defined here instead. LexEtymology.LanguageRS IS already a registered row
# in `REFERENCE_FIELD_MAP` -- reused verbatim via `field_specs_for` rather
# than redefined, so there is exactly one `target_list_path` lambda per
# field in the whole codebase.
#
# NB: there is deliberately no `_TRANSLATION_REF_SPECS` / CmTranslation row
# here -- see this module's docstring note above (full-copy-engine-defects
# finding #3): `ExampleOperations` already owns `TranslationsOC` end-to-end
# at the Examples-sync level, so a second, walk-driven creation path here
# was a redundant duplicate-object bug, not a missing feature.

_EXAMPLE_REF_SPECS: tuple = (
    ReferenceFieldSpec(
        owner_class="LexExampleSentence",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: target.Cache.LangProject.LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexExampleSentence",
        field_name="DoNotPublishInRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: target.Cache.LangProject.LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),
)

_ETYMOLOGY_REF_SPECS: tuple = _references.field_specs_for("LexEtymology")
_EXTENDED_NOTE_REF_SPECS: tuple = _references.field_specs_for("LexExtendedNote")


# Per-factory `create_kind` (this cycle's fix; models.OwnedCreateKind) --
# confirmed live via MCP against Ejagham Mini: only 2 of these 5 factories
# actually share the OWNER_TAKING `Create(guid, owner)` shape this table
# uniformly (and incorrectly) assumed before this cycle. See
# `models.OwnedCreateKind`'s docstring for the three shapes.
OWNED_OBJECT_MAP: tuple = (
    OwnedObjectSpec(
        owner_class="LexSense",
        owning_field="ExamplesOS",
        factory="ILexExampleSentenceFactory",
        child_refs=_EXAMPLE_REF_SPECS,
        recurse=False,
        create_kind=OwnedCreateKind.OWNER_TAKING,
    ),
    OwnedObjectSpec(
        owner_class="LexEntry",
        owning_field="PronunciationsOS",
        factory="ILexPronunciationFactory",
        child_refs=(),
        recurse=False,
        # ILexPronunciationFactory has only Create()/Create(Guid) -- unowned.
        create_kind=OwnedCreateKind.UNOWNED_THEN_ADD,
    ),
    OwnedObjectSpec(
        owner_class="LexEntry",
        owning_field="EtymologyOS",
        factory="ILexEtymologyFactory",
        child_refs=_ETYMOLOGY_REF_SPECS,
        recurse=False,
        # ILexEtymologyFactory has only Create()/Create(Guid) -- unowned.
        create_kind=OwnedCreateKind.UNOWNED_THEN_ADD,
    ),
    OwnedObjectSpec(
        owner_class="LexSense",
        owning_field="SensesOS",
        factory="ILexSenseFactory",
        child_refs=(),
        recurse=True,
        create_kind=OwnedCreateKind.OWNER_TAKING,
    ),
    # Cycle-17 correction (lead-corrected SC-004 ruling): LexSense.ExtendedNoteOS
    # owns LexExtendedNote (clid 5134) -- confirmed live via reflection against
    # SIL.LCModel.dll: `ILexExtendedNoteFactory` has ONLY the base
    # `Create()`/`Create(Guid)` overloads (no `(Guid, owner)` overload) ->
    # UNOWNED_THEN_ADD, same shape as Pronunciation/Etymology.
    OwnedObjectSpec(
        owner_class="LexSense",
        owning_field="ExtendedNoteOS",
        factory="ILexExtendedNoteFactory",
        child_refs=_EXTENDED_NOTE_REF_SPECS,
        recurse=False,
        create_kind=OwnedCreateKind.UNOWNED_THEN_ADD,
    ),
    # LexExtendedNote.ExamplesOS: reproduced via the SAME child-example
    # machinery LexSense.ExamplesOS already uses (same `_EXAMPLE_REF_SPECS`
    # child_refs table, same `ILexExampleSentenceFactory` factory name) --
    # NOT a fork of that closure, just a second OWNED_OBJECT_MAP row so
    # `walk_owned_children`'s unconditional "recurse into every created
    # child's own owned collections" leg (this module's own docstring)
    # picks it up when it re-walks the newly-created LexExtendedNote.
    # `ILexExampleSentenceFactory.Create(Guid, ILexSense owner)` has NO
    # overload accepting an `ILexExtendedNote` owner (confirmed live via
    # reflection) -- so this row uses `UNOWNED_THEN_ADD`
    # (`factory.Create(guid)` then `new_note.ExamplesOS.Add(...)`), reusing
    # the SAME factory's base `Create(Guid)` overload every UNOWNED_THEN_ADD
    # row already relies on, rather than the sense-owned row's
    # `Create(Guid, owner)` overload.
    #
    # Owning-field collision note: this shares `owning_field="ExamplesOS"`
    # with the `LexSense.ExamplesOS` row above -- `_matches_owner_class`'s
    # real-`ClassName` dispatch is what disambiguates the two (see that
    # function's own docstring, "two DIFFERENT owner_class rows sharing the
    # same owning_field"); a live `ICmObject.ClassName` always distinguishes
    # them correctly. Any caller/fake passing a bare object with NO
    # `ClassName` (the `hasattr`-only fallback) MUST set an explicit
    # `.ClassName` to avoid double-matching -- see
    # `test_owned_object_walk.py`'s `_FakeSourceSense`/new `_FakeExtendedNote`.
    OwnedObjectSpec(
        owner_class="LexExtendedNote",
        owning_field="ExamplesOS",
        factory="ILexExampleSentenceFactory",
        child_refs=_EXAMPLE_REF_SPECS,
        recurse=False,
        create_kind=OwnedCreateKind.UNOWNED_THEN_ADD,
    ),
)


# ============================================================================
# Small helpers
# ============================================================================

def _resolve_service_type(name: str):
    """Best-effort .NET interface TYPE for `project.GetService(interface_type)`
    (the flexicon service-locator idiom -- `FLExProject.GetService` resolves
    by TYPE, not name). Falls back to the bare `name` string when
    `SIL.LCModel` is unavailable (unit tests without a live host) -- test
    doubles' `GetService` is keyed by this same string, so the fallback is
    directly usable by fakes without any monkeypatching."""
    try:
        import SIL.LCModel as _lcm  # lazy -- not available outside a live host
    except ImportError:
        return name
    return getattr(_lcm, name, name)


def _get_owned_factory(target, name: str):
    """Resolve the owned-child factory for `name` (e.g.
    "ILexExampleSentenceFactory") off `target.GetService(...)`.

    Tries the real .NET interface TYPE first (`_resolve_service_type`) --
    the correct production call, matching real `FLExProject.GetService`,
    which resolves by type. Falls back to the bare string `name` on ANY
    failure (`target.GetService` itself raising, e.g. `KeyError` from a
    string-keyed test double) so this stays correct in three environments
    without special-casing any of them: (1) unit tests with no CLR loaded
    at all (`SIL.LCModel` unimportable -- `_resolve_service_type` already
    falls back to the string, first try succeeds); (2) unit tests where an
    EARLIER, unrelated test in the same pytest session has already
    triggered pythonnet's CLR bootstrap (`SIL.LCModel` becomes genuinely
    importable process-wide from then on, so `_resolve_service_type`
    returns a REAL interface type that a string-keyed fake's `GetService`
    cannot look up -- first try raises, the string retry succeeds); (3) a
    live FLEx host, where the real type is what `GetService` actually
    expects (first try succeeds, no retry needed)."""
    factory_iface = _resolve_service_type(name)
    try:
        return target.GetService(factory_iface)
    except Exception:
        if factory_iface is name:
            raise
        return target.GetService(name)


def _guid_for_create(guid_str: str):
    """Best-effort .NET Guid for a factory `.Create(guid, owner)` call,
    mirroring the proven `DotNetGuid.Parse(s_guid)` idiom already used by
    `Lib/categories.py`. Falls back to the raw string when `System` is
    unavailable (unit tests without a live host); a malformed guid string
    also falls back to the raw string rather than raising (matches
    categories.py's own tolerance of a Parse failure elsewhere)."""
    try:
        from System import Guid as _DotNetGuid  # lazy -- not available outside a live host
    except ImportError:
        return guid_str
    try:
        return _DotNetGuid.Parse(guid_str)
    except Exception:
        return guid_str


def _sync_ops_name(owning_field: str) -> str:
    """Derive the flexicon sync-ops namespace attribute (e.g. `project.Examples`)
    from an owning-field name (e.g. "ExamplesOS") by stripping the trailing
    two-letter LCM cardinality suffix (OS/OC/RC/RS) -- "ExamplesOS" ->
    "Examples", "TranslationsOC" -> "Translations", "SensesOS" -> "Senses",
    etc. Matches every sync-ops namespace already used throughout
    `Lib/categories.py` (`context.source_handle.Senses`, `.Examples`, ...)."""
    if owning_field.endswith(("OS", "OC", "RC", "RS")):
        return owning_field[:-2]
    return owning_field


def _child_class_name(factory_name: str) -> str:
    """Derive the LCM class name a factory creates (e.g.
    "ILexExampleSentenceFactory" -> "LexExampleSentence") for
    `residue.apply_residue`'s `class_name` parameter -- stripping the
    leading `I` and trailing `Factory` off the flexicon factory-service
    name. Avoids needing a live `ICmObject(obj).ClassName` cast (unavailable
    without a live host) just to pick a residue carrier."""
    name = factory_name
    if name.startswith("I"):
        name = name[1:]
    if name.endswith("Factory"):
        name = name[: -len("Factory")]
    return name


def _owner_class_name(obj):
    """Best-effort real LCM `ClassName` for `obj`, or `None` when
    unavailable (host-free unit-test fakes that don't model `ClassName` at
    all). Mirrors `categories._class_name_of` exactly -- kept as a separate
    copy here (rather than importing that private helper) to avoid a
    module-load-order dependency on `categories.py` at import time (the
    same posture `_apply_full_sense_reference_fields` already documents for
    its OWN lazy `categories` import).

    QC P1a fix: this is what lets `_matches_owner_class` disambiguate an
    `OWNED_OBJECT_MAP` row by the owner's REAL class rather than by
    duck-typed `hasattr` alone -- a real `ILexEntry` happens to expose a
    `SensesOS` attribute too (its own top-level senses), which `hasattr`
    dispatch alone cannot tell apart from an `ILexSense.SensesOS` owned
    child row."""
    try:
        from SIL.LCModel import ICmObject
        name = ICmObject(obj).ClassName
        if isinstance(name, str) and name:
            return name
    except Exception:  # noqa: BLE001 -- fall through to the fake ladder
        pass
    for attr in ("ClassName", "class_name"):
        try:
            name = getattr(obj, attr, None)
        except Exception:  # noqa: BLE001 -- unreadable, not absent
            return None
        if isinstance(name, str) and name:
            return name
    return None


def _matches_owner_class(spec, src_owner) -> bool:
    """QC P1a fix -- does `spec` (an `OWNED_OBJECT_MAP` row) apply to
    `src_owner`?

    Real `ClassName` available (a live LCM object, or any fake that models
    it): match STRUCTURALLY, by `spec.owner_class == ClassName` -- this is
    what actually disambiguates the `ILexEntry.SensesOS` vs
    `ILexSense.SensesOS` collision the duck-typed `hasattr`-only dispatch
    could not (a real `ILexEntry` passed here now correctly does NOT match
    the `LexSense.SensesOS` row, `ClassName` being "LexEntry").

    No `ClassName` available at all (host-free fakes that don't model it,
    e.g. this module's own unit tests) -- fall back to the PRE-existing
    duck-typed `hasattr(src_owner, spec.owning_field)` posture, same as
    before this fix, disambiguated ONLY by the caller's explicit
    `owning_fields` filter when given (unchanged behavior for every
    existing caller/test).
    """
    class_name = _owner_class_name(src_owner)
    if class_name is not None:
        return spec.owner_class == class_name
    return hasattr(src_owner, spec.owning_field)


def _iter_owned_child_specs(src_owner, owning_fields=None):
    """The ONE owned-child dispatcher (#283): `(spec, src_children)` for
    every `OWNED_OBJECT_MAP` row applicable to `src_owner`, in map order.
    `walk_owned_children` (Move) and `plan_owned_object_decisions`
    (Preview) both consume this -- the traversal/filter decision exists
    once, so the twins cannot drift on which children exist."""
    for spec in OWNED_OBJECT_MAP:
        if owning_fields is not None and spec.owning_field not in owning_fields:
            continue
        if not _matches_owner_class(spec, src_owner):
            continue
        try:
            src_children = list(getattr(src_owner, spec.owning_field) or [])
        except TypeError:
            continue
        yield spec, src_children


def _dropped_key(record) -> tuple:
    """Same dedup identity key as `categories._dropped_key` / issue #169
    relocation-aware `dropped_dedup_key`."""
    return _dropped_dedup_key(record)


def _append_dropped(dropped: list, record) -> None:
    """Append `record` unless an equivalent one (same `_dropped_key`) is
    already present -- mirrors `categories._append_dropped_once`."""
    key = _dropped_key(record)
    for existing in dropped:
        if _dropped_key(existing) == key:
            return
    dropped.append(record)


def _skip_category_for_owned_plan(record, ctx=None):
    cat = getattr(ctx, "_closure_category", None) if ctx is not None else None
    if cat is not None:
        return cat
    if record.owner_kind == "CmTranslation":
        return GrammarCategory.SENSE
    if record.field_name == "StemNameRA":
        return GrammarCategory.AFFIXES
    if record.field_name in ("PhoneEnvRC", "PositionRS"):
        return GrammarCategory.PH_ENVIRONMENT
    if record.owner_kind == "MoAlloAdhocProhib":
        return GrammarCategory.ADHOC_COMPOUND_RULES
    return GrammarCategory.STEMS


def _report_owned_plan_drop(dropped, record, ctx=None) -> None:
    """Preview owned-object plan loss: ``context._dropped``, then
    ``context._exec_skips``, else closure-local ``dropped`` (#452 / #731)."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=_skip_category_for_owned_plan(record, ctx),
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)



def _skip_category_for_owned(record, ctx=None):
    cat = getattr(ctx, "_closure_category", None) if ctx is not None else None
    if cat is not None:
        return cat
    if record.owner_kind == "CmTranslation":
        return GrammarCategory.SENSE
    if record.field_name == "StemNameRA":
        return GrammarCategory.AFFIXES
    if record.field_name in ("PhoneEnvRC", "PositionRS"):
        return GrammarCategory.PH_ENVIRONMENT
    if record.owner_kind == "MoAlloAdhocProhib":
        return GrammarCategory.ADHOC_COMPOUND_RULES
    return GrammarCategory.STEMS


def _report_owned_child_ref_drop(dropped, record, ctx=None) -> None:
    """Issue #448 / #725: owned child-ref loss -- ``context._dropped`` when
    wired, else ``context._exec_skips``, else the closure local ``dropped``
    list (after context sinks, so throwaway ``dropped=[]`` does not hide
    exec-skips-only harness losses)."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=_skip_category_for_owned(record, ctx),
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)


def _report_owned_drop(dropped, record, ctx=None) -> None:
    """Issue #446 / #725 / #729: owned-child loss -- ``context._dropped`` when wired,
    else ``context._exec_skips``, else the closure's local ``dropped`` list."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=_skip_category_for_owned(record, ctx),
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)


def _append_owned_report(dropped, record, ctx=None) -> None:
    """FR-010 owned report: drop list when wired, else run-report Skip (#444 / #727 / #778)."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=_skip_category_for_owned(record, ctx),
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)


def _append_owned_drop(dropped, record, ctx=None) -> None:
    """FR-010 owned report: drop list when wired, else run-report Skip (#408 / #727)."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=_skip_category_for_owned(record, ctx),
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)


def _append_msenv_drop(dropped, record, ctx=None) -> None:
    """MsEnv FR-010 report: drop list when wired, else run-report Skip (#406 / #727)."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        cat = getattr(ctx, "_closure_category", None) or GrammarCategory.AFFIXES
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=cat,
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)


def _enrich(record, owner_guid: str, owner_label: str):
    """Legacy restamp for locally-built hollow records. Reference-module
    drops are already owned (#285) and must not go through this."""
    return dataclasses.replace(record, owner_guid=owner_guid, owner_label=owner_label)


def _iter_ref_items(spec, src_obj):
    """Return the source items a `ReferenceFieldSpec` yields off `src_obj`:
    the single value for ATOMIC, or the members for COLLECTION/SEQUENCE.
    Empty when the field is unset/absent (never raises) -- mirrors
    `categories._iter_reference_items`."""
    src_val = getattr(src_obj, spec.field_name, None)
    if spec.cardinality == ReferenceCardinality.ATOMIC:
        return [src_val] if src_val is not None else []
    try:
        return list(src_val) if src_val else []
    except TypeError:
        return []


# ============================================================================
# Child reference-field resolution
# ============================================================================

def _apply_child_refs(child_refs, src_child, new_child, ctx, tag, resolver_cache, dropped) -> None:
    """Route every `child_refs` `ReferenceFieldSpec` for one owned child
    through `references.decide_reference`/`apply_reference`, exactly the
    same decide/apply dispatch `categories._apply_reference_fields` runs for
    top-level entry/sense reference fields -- just driven by an explicit
    `child_refs` tuple instead of `references.field_specs_for(owner_class)`,
    since some of these rows (LexExampleSentence's own DoNotPublishInRC/
    PublishIn) are not registered in the global `REFERENCE_FIELD_MAP`.

    Never raises: any exception from `apply_reference` (including .NET
    failures that are not `RuntimeError`/`AttributeError`/`TypeError`), and
    `ImportError` from the lazy `categories` import on the collection-Add
    path, are logged or recorded as a `DroppedItemRecord` (Principle I /
    #325 / #344)."""
    if not child_refs:
        return
    target = ctx.target_handle
    source = ctx.source_handle
    ws_map = getattr(ctx, "_ws_map", None)
    owner_guid = _references._guid_str(src_child)
    owner_label = _references._item_label(src_child)
    for spec in child_refs:
        atomic = spec.cardinality == ReferenceCardinality.ATOMIC
        for item in _iter_ref_items(spec, src_child):
            # Issue #287: planned record wins over re-deciding.
            decision = _references.decide_or_planned(
                item, target, spec, resolver_cache, source=source,
                owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
                context=ctx)
            if decision is None:
                continue
            owner_target = new_child if atomic else None
            try:
                resolved = _references.apply_reference(
                    decision, target, owner_target, spec, resolver_cache, tag,
                    ws_map=ws_map, source=source, dropped=dropped,
                    owner_guid=owner_guid, owner_label=owner_label,
                )
            except _references.UnmappedItemClassError as exc:
                _report_owned_child_ref_drop(dropped, exc.dropped, ctx)  # #285
                continue
            except Exception as exc:  # noqa: BLE001 -- never-silent (#325)
                item = getattr(decision, "source_item", None)
                item_guid = _references._guid_str(item)
                log_fn = _log.error if isinstance(exc, RuntimeError) else _log.warning
                log_fn(
                    "owned._apply_child_refs: apply_reference failed for %s.%s "
                    "(item=%s): %s",
                    spec.owner_class, spec.field_name, item_guid, exc,
                    exc_info=True,
                )
                _report_owned_child_ref_drop(dropped, DroppedItemRecord(
                    owner_kind=spec.owner_class,
                    owner_guid=owner_guid,
                    owner_label=owner_label,
                    field_name=spec.field_name,
                    item_name=_references._item_label(item) if item else "",
                    item_guid=item_guid,
                    reason=(
                        f"apply_reference failed: {type(exc).__name__}: {exc}"),
                ), ctx)
                continue
            if not atomic and resolved is not None:
                owner_coll = getattr(new_child, spec.field_name, None)
                if owner_coll is not None:
                    try:
                        if __package__:
                            from . import categories as _categories
                        else:
                            import categories as _categories  # type: ignore
                    except ImportError as exc:
                        _log.warning(
                            "owned._apply_child_refs: categories import "
                            "failed -- cannot Add to %s.%s: %s",
                            spec.owner_class, spec.field_name, exc,
                            exc_info=True,
                        )
                        _report_owned_child_ref_drop(dropped, DroppedItemRecord(
                            owner_kind=spec.owner_class,
                            owner_guid=owner_guid,
                            owner_label=owner_label,
                            field_name=spec.field_name,
                            item_name=_references._item_label(item),
                            item_guid=_references._guid_str(item),
                            reason=(
                                "reference collection write failed: "
                                f"categories import failed: {exc}"
                            ),
                        ), ctx)
                    else:
                        _categories._add_resolved_to_reference_collection(
                            owner_coll, resolved, dropped=dropped,
                            owner_class=spec.owner_class,
                            owner_guid=owner_guid,
                            src_obj=src_child,
                            field_name=spec.field_name,
                            source_item=item,
                            context=ctx,
                        )


def _lazy_import_pictures():
    """Deferred `pictures` import for the sub-sense picture passes (#352)."""
    if __package__:
        from . import pictures as _pictures
    else:
        import pictures as _pictures  # type: ignore
    return _pictures


def _report_subsense_import_drop(src_child, owner_class, dropped, ctx, *, field_name,
                                 reason) -> None:
    """Issue #350 / #352 / #138: lazy-import failure on a recursed sub-sense."""
    owner_guid = _references._guid_str(src_child)
    owner_label = _references._item_label(src_child)
    record = DroppedItemRecord(
        owner_kind=owner_class,
        owner_guid=owner_guid,
        owner_label=owner_label,
        field_name=field_name,
        item_name=owner_label,
        item_guid=owner_guid,
        reason=reason,
    )
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _append_dropped(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        cat = getattr(ctx, "_closure_category", None) or GrammarCategory.SENSE
        exec_skips.append(Skip(
            category=cat,
            source_guid=(owner_guid or "?").lower(),
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{field_name}: {owner_label} — {reason}",
        ))
        return
    if dropped is not None:
        _append_dropped(dropped, record)


def _report_subsense_pictures_import_failed(src_child, owner_class, dropped,
                                            ctx=None) -> None:
    """Never-silent twin for a failed lazy import on sub-sense pictures (#352)."""
    _report_subsense_import_drop(
        src_child, owner_class, dropped, ctx,
        field_name="PicturesOS",
        reason="pictures import failed; sub-sense pictures not wired",
    )


def _lazy_import_categories():
    """Deferred `categories` import shared by the sub-sense reference passes."""
    if __package__:
        from . import categories as _categories
    else:
        import categories as _categories  # type: ignore
    return _categories


def _report_subsense_categories_import_failed(src_child, owner_class, dropped,
                                              ctx=None) -> None:
    """Never-silent twin for a failed lazy import on the sub-sense reference pass (#350)."""
    _report_subsense_import_drop(
        src_child, owner_class, dropped, ctx,
        field_name="(reference fields)",
        reason="categories import failed; sub-sense reference fields not wired",
    )


def _apply_full_sense_reference_fields(owner_class, src_child, new_child, ctx, tag,
                                        resolver_cache, dropped) -> None:
    """Recursive sub-sense leg (`OwnedObjectSpec.recurse`): give the newly
    created sub-sense the SAME reference-field treatment a top-level sense
    gets (SenseTypeRA, UsageTypesRC, DomainTypesRC, AnthroCodesRC,
    DialectLabelsRS, StatusRA, SemanticDomainsRC, PublishIn,
    DoNotPublishInRC, DoNotShowMainEntryInRC) by reusing
    `categories._apply_reference_fields` -- the SAME function
    `Lib/categories.py._walk_lex_entry_closure` calls for every top-level
    sense -- rather than duplicating its decide/apply loop.

    Lazy import (deferred to call time): `categories.py` does not import
    `owned.py` at module scope today (T030, wiring this walk into the live
    entry/sense closure, is a separate future task) -- deferring the import
    to call time means neither module has to resolve the other at import
    time regardless of load order, so this stays safe even once T030 adds
    the reverse (categories -> owned) call and makes the dependency
    genuinely mutual at runtime."""
    try:
        _categories = _lazy_import_categories()
    except ImportError as exc:  # pragma: no cover -- categories.py is always present
        _log.warning(
            "owned._apply_full_sense_reference_fields: could not import "
            "categories.py -- skipping the full %s reference-field pass for "
            "a recursively-copied sub-sense (only its own child_refs, if "
            "any, were applied): %s", owner_class, exc,
        )
        _report_subsense_categories_import_failed(
            src_child, owner_class, dropped, ctx)
        return
    ws_map = getattr(ctx, "_ws_map", None)
    owner_guid = _references._guid_str(src_child)
    _categories._apply_reference_fields(
        owner_class, src_child, new_child, ctx.target_handle, tag,
        resolver_cache, dropped, ws_map=ws_map, source=ctx.source_handle,
        owner_guid=owner_guid, context=ctx,
    )
    # Issue #136: the 030 appendix/thesaurus resolvers and the 029 picture
    # seam are NOT part of `_apply_reference_fields`; top-level senses get
    # them from `_walk_lex_entry_closure`, so a sub-sense must get the SAME
    # three calls here (any depth: this runs once per recursed sub-sense).
    _categories._resolve_sense_appendixes(
        src_child, new_child, ctx.target_handle, dropped, context=ctx)
    _categories._resolve_sense_thesaurus_items(
        src_child, new_child, ctx.target_handle, resolver_cache, dropped,
        tag=tag, ws_map=ws_map, source=ctx.source_handle, context=ctx)
    _categories._report_dropped_sense_scope_gaps(src_child, dropped)
    try:
        _pictures = _lazy_import_pictures()
    except ImportError as exc:  # pragma: no cover
        _log.warning(
            "owned._apply_full_sense_reference_fields: could not import "
            "pictures.py -- skipping sense pictures for a recursively-copied "
            "sub-sense (%s): %s", owner_class, exc,
        )
        _report_subsense_pictures_import_failed(
            src_child, owner_class, dropped, ctx)
        return
    _pictures.reproduce_sense_pictures(
        src_child, new_child, ctx, tag, resolver_cache, dropped)


def _register_copy_set(ctx, guid: str, value) -> None:
    """QC P1 fix (feature 024): register `guid -> value` into `ctx._copy_set`,
    late-initializing (and PERSISTING via `object.__setattr__`, matching
    `TransferContext`'s frozen-dataclass posture) the dict onto `ctx` when
    it isn't there yet -- the SAME per-run copy-set convention
    `Lib/categories.py`'s entry/top-level-sense registration sites use.
    Called for a recursively-copied sub-sense (`OwnedObjectSpec.recurse`) so
    the copy set stays symmetric with top-level entry/sense registration: a
    lexical relation whose member is a copied sub-sense must find that
    sub-sense's own GUID here, not just its owning top-level sense's.
    No-op when `guid` is falsy (mirrors every other copy-set write site,
    which never registers an empty-string GUID).

    Feature 024 (single-final-pass redesign): this is REGISTRATION only --
    the sub-sense DISCOVERY wrappers that used to sit right after each call
    site (`_reproduce_lex_relations_for_recursed_child`/`_plan_lex_relations_
    for_recursed_child`) are removed. `categories.reproduce_all_lexical_
    relations`/`plan_all_lexical_relations` (the sole lexrel path, see
    `Lib/categories.py`'s T031 section banner) run once, later, over the
    complete, fully-assembled `ctx._copy_set` -- which needs this
    registration to be complete, hence why it stays."""
    if not guid:
        return
    copy_set = getattr(ctx, "_copy_set", None)
    if copy_set is None:
        copy_set = {}
        object.__setattr__(ctx, "_copy_set", copy_set)
    copy_set[guid] = value


# ============================================================================
# T028 -- walk_owned_children
# ============================================================================

_VISITED_KEY = "__owned_walk_visited_guids__"


def _first_available_item(target_list):
    """Best-effort FIRST top-level item in `target_list` (an
    ICmPossibilityList-shaped container's `PossibilitiesOS`), or `None`
    when absent/empty. Used by the OWNER_PLUS_TYPE fallback (FIX 2) to find
    a content-preserving substitute type when the source's own type does
    not resolve. Never raises."""
    if target_list is None:
        return None
    try:
        items = list(getattr(target_list, "PossibilitiesOS", None) or [])
    except TypeError:
        return None
    return items[0] if items else None


def _create_owner_plus_type_child(spec, src_child, new_owner, ctx, tag, resolver_cache,
                                   dropped, guid, factory, parsed_guid):
    """OWNER_PLUS_TYPE create (FIX 2, lead-decided fallback policy):
    `ICmTranslationFactory.Create(owner, translationType, guid)` requires
    the type resolved BEFORE create -- there is no create-then-set-type
    overload (confirmed live via MCP). Resolve `spec.type_ref_field` (e.g.
    "TypeRA") through the SAME `decide_reference`/`apply_reference` path
    every other child ref field uses.

    Policy (never silently mislabel or drop):
    - resolves            -> use the resolved target item.
    - does NOT resolve, target has >=1 type item available -> substitute the
      FIRST available target type + report a DroppedItemRecord (reason
      "translation type unresolved; substituted <fallback>").
    - does NOT resolve, target has NO type item at all -> skip creating this
      child entirely + report a DroppedItemRecord (reason "no translation
      type available in target"). Returns `None` in that case (a genuine
      skip, not a create failure -- the caller must not double-report it).
    """
    target = ctx.target_handle
    source = ctx.source_handle
    ws_map = getattr(ctx, "_ws_map", None)
    owner_guid = _references._guid_str(src_child)
    owner_label = _references._item_label(src_child)

    type_spec = next(
        (r for r in spec.child_refs if r.field_name == spec.type_ref_field), None)
    source_type_item = (
        getattr(src_child, spec.type_ref_field, None) if type_spec is not None else None
    )
    resolved_type = None

    if type_spec is not None and source_type_item is not None:
        # Issue #287: planned record wins over re-deciding.
        decision = _references.decide_or_planned(
            source_type_item, target, type_spec, resolver_cache, source=source,
            owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
            context=ctx)
        if decision is not None:
            try:
                resolved_type = _references.apply_reference(
                    decision, target, None, type_spec, resolver_cache, tag,
                    ws_map=ws_map, source=source, dropped=dropped,
                    owner_guid=owner_guid, owner_label=owner_label,
                )
            except _references.UnmappedItemClassError as exc:
                _report_owned_drop(dropped, exc.dropped, ctx)  # already owned (#285)
            except Exception as exc:  # noqa: BLE001 -- never-silent (#346 / #325)
                log_fn = _log.error if isinstance(exc, RuntimeError) else _log.warning
                log_fn(
                    "owned._create_owner_plus_type_child: apply_reference "
                    "failed for %s.%s: %s",
                    spec.owner_class, spec.type_ref_field, exc, exc_info=True,
                )
                _append_dropped(dropped, DroppedItemRecord(
                    owner_kind=spec.owner_class,
                    owner_guid=owner_guid,
                    owner_label=owner_label,
                    field_name=spec.type_ref_field or "TypeRA",
                    item_name=(
                        _references._item_label(source_type_item)
                        if source_type_item is not None else ""
                    ),
                    item_guid=(
                        _references._guid_str(source_type_item)
                        if source_type_item is not None else ""
                    ),
                    reason=(
                        f"apply_reference failed: {type(exc).__name__}: {exc}"),
                ))

    if resolved_type is None:
        fallback = _first_available_item(
            type_spec.target_list_path(target) if type_spec is not None else None)
        if fallback is not None:
            resolved_type = fallback
            fallback_label = _references._item_label(fallback) or repr(fallback)
            _report_owned_drop(dropped, DroppedItemRecord(
                owner_kind="CmTranslation",
                owner_guid=guid,
                owner_label=owner_label,
                field_name=spec.type_ref_field or "TypeRA",
                item_name=(
                    _references._item_label(source_type_item)
                    if source_type_item is not None else ""
                ),
                item_guid=(
                    _references._guid_str(source_type_item)
                    if source_type_item is not None else ""
                ),
                reason=f"translation type unresolved; substituted {fallback_label}",
            ), ctx)
        else:
            _report_owned_drop(dropped, DroppedItemRecord(
                owner_kind=spec.owner_class,
                owner_guid=owner_guid,
                owner_label=owner_label,
                field_name=spec.owning_field,
                item_name=owner_label,
                item_guid=guid,
                reason="no translation type available in target",
            ), ctx)
            return None

    return factory.Create(new_owner, resolved_type, parsed_guid)


def _create_owned_child(spec, src_child, new_owner, ctx, tag, resolver_cache, dropped, guid):
    """Create one owned child per `spec.create_kind` (this cycle's fix --
    `models.OwnedCreateKind`; see its docstring for the three shapes).
    Returns the created child, or `None` when the OWNER_PLUS_TYPE fallback
    policy decides to skip creation entirely (already reported its own
    `DroppedItemRecord` -- not a create failure)."""
    target = ctx.target_handle
    factory = _get_owned_factory(target, spec.factory)
    parsed_guid = _guid_for_create(guid)

    if spec.create_kind == OwnedCreateKind.UNOWNED_THEN_ADD:
        new_child = factory.Create(parsed_guid)
        # R6 verified write (#865): a silent Add no-op must not return an
        # unowned child as created -- raise so the caller's create-failure
        # sink reports it. Already-present (factory auto-owned) is success.
        ok, detail = _verified_write.verified_add(
            getattr(new_owner, spec.owning_field), new_child,
            item_guid=guid or _references._guid_str(new_child),
            label=spec.owning_field, catch=(Exception,),
            skip_if_present=True, log=_log)
        if not ok:
            if "returned normally" in detail:
                detail = ("Add returned normally but the child is absent "
                          "from the owning collection on read-back")
            raise RuntimeError(detail)
        return new_child

    if spec.create_kind == OwnedCreateKind.OWNER_PLUS_TYPE:
        return _create_owner_plus_type_child(
            spec, src_child, new_owner, ctx, tag, resolver_cache, dropped, guid,
            factory, parsed_guid,
        )

    # OWNER_TAKING (default): factory owns/adds the new child itself.
    return factory.Create(parsed_guid, new_owner)


def _custom_values():
    """`Lib/custom_values.py`, imported lazily like this module's other
    cross-module helpers."""
    if __package__:
        from . import custom_values
    else:  # pragma: no cover
        import custom_values  # type: ignore
    return custom_values


def _report_missing_translation_types(src_child, target, dropped, ctx=None) -> set:
    """Translation types (lowercased GUIDs) used by `src_child`'s
    `TranslationsOC` that the target lacks, each reported as a lost `TypeRA`.

    flexicon's `ExampleOperations.ApplySyncableProperties` rejects the WHOLE
    example over one such type (flexicon #986), so Move clears them from the
    payload and the text arrives untyped. Read-only: Preview calls it too.
    Empty for a child with no `TranslationsOC`."""
    type_spec = None
    missing: set = set()
    for trans in getattr(src_child, "TranslationsOC", None) or ():
        type_item = getattr(trans, "TypeRA", None)
        type_guid = _references._guid_str(type_item)
        if not type_guid:
            continue
        if type_spec is None:
            type_spec, = _references.field_specs_for("CmTranslation")
        if _references._find_in_possibility_list(
                type_spec.target_list_path(target), type_guid) is not None:
            continue
        missing.add(type_guid)
        _append_owned_report(dropped, DroppedItemRecord(
            owner_kind="CmTranslation",
            owner_guid=_references._guid_str(trans),
            owner_label=_references._item_label(src_child),
            field_name="TypeRA",
            item_name=_references._item_label(type_item),
            item_guid=type_guid,
            reason="translation type absent in target; text kept without a type",
        ), ctx)
    return missing


def _translation_row_has_text(row) -> bool:
    """True when a sync payload row carries non-empty translation text."""
    if not isinstance(row, dict):
        return False
    trans = row.get("Translation") or {}
    return any(text for text in trans.values() if text)


def _report_example_translations_not_copied(
    props, new_child, owner_label, dropped, ctx=None,
) -> None:
    """After ExampleOperations sync, report translation rows that never landed (#318).

    flexicon before 4.14.0 skipped any ``TranslationsOC`` row with no
    resolvable ``TypeRA`` (warning only, no exception). GramTrans copies
    examples only through that sync path, so the loss was invisible until this
    reconciliation. flexicon >=4.14.0 (issues #985/#986) keeps untyped rows;
    when they land on ``new_child``, this function stays quiet."""
    if not isinstance(props, dict):
        return
    rows = props.get("TranslationsOC")
    if not isinstance(rows, list):
        return
    on_target = {
        (_references._guid_str(trans) or "").lower()
        for trans in getattr(new_child, "TranslationsOC", None) or ()
    }
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_guid = row.get("Guid")
        guid = (
            _references._guid_str(raw_guid)
            if not isinstance(raw_guid, str)
            else str(raw_guid).strip()
        )
        if not guid or not _translation_row_has_text(row):
            continue
        guid = guid.lower()
        if guid in on_target:
            continue
        reason = (
            "example translation without type not copied"
            if not (row.get("TypeRA") if isinstance(row, dict) else None)
            else "example translation not copied after sync"
        )
        _append_owned_report(dropped, DroppedItemRecord(
            owner_kind="CmTranslation",
            owner_guid=guid,
            owner_label=owner_label,
            field_name="TranslationsOC",
            item_name=guid,
            item_guid=guid,
            reason=reason,
        ), ctx)


def _copy_one_owned_child(spec, src_child, new_owner, ctx, tag, resolver_cache, dropped):
    """Create one owned child (one `spec.owning_field` member of `new_owner`),
    copy its syncable properties, resolve its `child_refs`, give it the full
    sense-reference treatment when `spec.recurse`, and tag it with residue.
    Returns the created child, or `None` on a create failure (reported as a
    `DroppedItemRecord` -- never silent) or an OWNER_PLUS_TYPE fallback skip
    (also already reported, see `_create_owner_plus_type_child`)."""
    target = ctx.target_handle
    source = ctx.source_handle
    guid = _references._guid_str(src_child)
    child_class_name = _child_class_name(spec.factory)

    try:
        new_child = _create_owned_child(
            spec, src_child, new_owner, ctx, tag, resolver_cache, dropped, guid)
    except Exception as exc:
        # Create() on a real LCM/COM factory can raise a wide variety of
        # runtime exception types (matches the existing bare `except
        # Exception` around `ILexSenseFactory.Create` in
        # `categories._walk_lex_entry_closure`) -- but unlike that
        # precedent, this is never a silent swallow: it is logged AND
        # reported as a `DroppedItemRecord` (Principle I).
        _log.warning(
            "owned._copy_one_owned_child: create failed for %s.%s (guid=%s): %s",
            spec.owner_class, spec.owning_field, guid, exc, exc_info=True,
        )
        _report_owned_drop(dropped, DroppedItemRecord(
            owner_kind=spec.owner_class,
            owner_guid=guid,
            owner_label=_references._item_label(src_child),
            field_name=spec.owning_field,
            item_name=_references._item_label(src_child),
            item_guid=guid,
            reason=f"create failed: {exc}",
        ), ctx)
        return None

    if new_child is None:
        # OWNER_PLUS_TYPE fallback skip (`_create_owner_plus_type_child`
        # already appended its own DroppedItemRecord) -- not a create
        # failure, just nothing further to do for this child.
        return None

    sync_name = _sync_ops_name(spec.owning_field)
    ws_map = getattr(ctx, "_ws_map", None)
    try:
        src_ops = getattr(source, sync_name)
        tgt_ops = getattr(target, sync_name)
        props = _read_syncable_props(src_ops, src_child, ws_map)
        missing_types = _report_missing_translation_types(
            src_child, target, dropped, ctx)
        if missing_types:
            for row in props["TranslationsOC"]:
                if (row["TypeRA"] or "").lower() in missing_types:
                    row["TypeRA"] = None
        tgt_ops.ApplySyncableProperties(new_child, props, ws_map=ws_map)
        if child_class_name == "LexExampleSentence":
            _report_example_translations_not_copied(
                props, new_child, _references._item_label(src_child), dropped, ctx)
    except Exception as exc:
        # Broad on purpose: flexicon rejects a payload with FP_ParameterError
        # (e.g. a translation GUID already used in the target, flexicon #985),
        # which is neither AttributeError nor TypeError, and this walk never
        # raises. Same posture as the create failure above.
        # QC P2 fix: a swallowed sync-props failure used to leave a
        # content-less child shell with NO record at all -- a fidelity
        # loss just as real as an unresolved reference field (Principle I).
        # Logged AND reported now, never silently swallowed.
        _log.warning(
            "owned._copy_one_owned_child: syncable-property copy failed for "
            "%s.%s (guid=%s): %s", spec.owner_class, spec.owning_field, guid, exc,
        )
        _report_owned_drop(dropped, DroppedItemRecord(
            owner_kind=spec.owner_class,
            owner_guid=guid,
            owner_label=_references._item_label(src_child),
            field_name=spec.owning_field,
            item_name=_references._item_label(src_child),
            item_guid=guid,
            reason=f"child content not copied: {exc}",
        ), ctx)

    # Issue #135: text fields GetSyncableProperties omits (sub-senses,
    # pronunciations, etymologies).
    if __package__:
        from .scalar_fields import copy_supplemental_fields as _copy_supp
    else:
        from scalar_fields import copy_supplemental_fields as _copy_supp  # type: ignore
    _copy_supp(child_class_name, src_child, new_child, source=source,
               target=target, ws_map=ws_map, dropped=dropped, owner_guid=guid,
               owner_label=_references._item_label(src_child), ctx=ctx)
    # Issue #306: custom fields of sub-senses and examples.
    _custom_values().fill(ctx, child_class_name, src_child, new_child, dropped,
                          guid, _references._item_label(src_child))

    child_refs = spec.child_refs
    if spec.create_kind == OwnedCreateKind.OWNER_PLUS_TYPE and spec.type_ref_field:
        # The type-determining ref was already resolved BEFORE create
        # (`_create_owner_plus_type_child`) and passed straight into
        # `factory.Create(owner, resolved_type, guid)` -- re-running it
        # through the generic child_refs loop below would just redundantly
        # re-decide/re-apply the same field.
        child_refs = tuple(r for r in child_refs if r.field_name != spec.type_ref_field)
    _apply_child_refs(child_refs, src_child, new_child, ctx, tag, resolver_cache, dropped)

    if spec.recurse:
        _apply_full_sense_reference_fields(
            child_class_name, src_child, new_child, ctx, tag, resolver_cache, dropped)
        # QC P1 fix (feature 024, FR-009 accuracy gap): register the copied
        # sub-sense into `ctx._copy_set` (source guid -> new target
        # sub-sense) -- symmetric with `categories.py`'s top-level
        # entry/sense registration -- so a relation whose member is this
        # sub-sense is found (never falsely reported "member not in copy
        # set") by the SOLE lexrel discovery/reproduction path,
        # `categories.reproduce_all_lexical_relations`'s single final pass
        # (feature 024, single-final-pass redesign -- the per-member
        # discovery wrapper that used to run immediately after this
        # registration is removed; the final pass runs once, later, over
        # the complete copy_set instead).
        _register_copy_set(ctx, guid, new_child)

    ws = getattr(getattr(target, "Cache", None), "DefaultAnalWs", None)
    try:
        if __package__:
            from .residue import apply_residue as _apply_residue
        else:
            from residue import apply_residue as _apply_residue  # type: ignore
        _apply_residue(new_child, ws, tag, class_name=child_class_name)
    except (AttributeError, TypeError):
        # A carrier-B-only class (e.g. CmTranslation) with no `Description`
        # on a bare test double, or any other duck-typing gap on a
        # freshly-created object -- matches this module's fail-soft posture
        # elsewhere; the residue trail for such an object is best-effort
        # only (same caveat `residue.apply_residue`'s own docstring notes
        # for freshly-created Layer-3 objects).
        pass

    return new_child


def walk_owned_children(src_owner, new_owner, ctx, tag, resolver_cache, dropped,
                         owning_fields=None) -> None:
    """T028 -- reproduce `src_owner`'s owned children under `new_owner` per
    `OWNED_OBJECT_MAP` (contracts/owned-object-walk.md).

    `owning_fields` (T030 wiring, optional): when given (a `frozenset` of
    owning-field names), restrict this call to the `OWNED_OBJECT_MAP` rows
    whose `owning_field` is a member -- e.g. `frozenset({"PronunciationsOS",
    "EtymologyOS"})` for an ENTRY-level call. `None` (the default) applies
    every row whose `owning_field` `src_owner` duck-types as present,
    exactly as before this parameter existed (every pre-T030 caller/test
    passes 6 positional args and gets this unfiltered behavior unchanged).

    Why this is needed at the entry level: `OWNED_OBJECT_MAP` includes a
    `LexSense.SensesOS` row (recurse=True, for SUB-sense recursion). A real
    `ILexEntry` ALSO happens to expose an attribute literally named
    `SensesOS` (its own top-level senses collection) -- `hasattr` duck-
    typing does not check `spec.owner_class`, only whether the attribute
    exists on whatever `src_owner` was passed. An unfiltered entry-level
    call would therefore ALSO match that row and try to re-create every
    top-level sense as a phantom "owned child" of the entry -- double-
    processing senses the closure's own `for src_sense in
    src_entry.SensesOS` loop (`categories._walk_lex_entry_closure`) already
    creates directly. `categories.py` passes `owning_fields={"PronunciationsOS",
    "EtymologyOS"}` for its entry-level call for exactly this reason, and
    leaves the sense-level call unfiltered (a `LexSense` does not duck-type
    Pronunciations/EtymologyOS, so only its own `ExamplesOS` + `SensesOS`
    -- the desired sub-sense leg -- match there).

    For every `OwnedObjectSpec` applicable to `src_owner` (QC P1a fix, this
    cycle: matched STRUCTURALLY by `src_owner`'s real `ClassName` against
    `spec.owner_class` -- see `_matches_owner_class` -- falling back to the
    pre-existing duck-typed `hasattr(src_owner, spec.owning_field)` posture
    only when no `ClassName` is available at all, e.g. a host-free unit-test
    fake), each member is: created per `spec.create_kind`
    (`models.OwnedCreateKind` -- `ctx.target_handle.GetService(spec.factory)`
    resolves the factory itself, then `_create_owned_child` dispatches the
    actual `.Create(...)` call shape),
    given its own syncable-property copy, had its `child_refs` resolved
    through `references.decide_reference`/`apply_reference`, and tagged with
    `apply_residue`. Ordering is preserved for every owning field (all
    `OWNED_OBJECT_MAP` rows are `OS`/`OC` LCM owning collections; members are
    walked and `.Add()`-ed in `src_owner`'s own iteration order).

    Every created child is then walked AGAIN, recursively, for its OWN
    owned children (e.g. an `ExtendedNoteOS` note's own `ExamplesOS`)
    regardless of `spec.recurse` -- that flag controls only whether the
    child ALSO gets
    the full top-level-sense reference-field treatment
    (`_apply_full_sense_reference_fields`, sub-senses only), not whether its
    own owned collections are walked.

    Termination guarantee (cyclic/self-referential data): `resolver_cache`
    carries a private `_owner_guid` stack (the GUIDs currently being walked,
    on the current recursion path). A child whose GUID is already on that
    stack is NOT re-entered -- it is reported as one `DroppedItemRecord`
    (reason "cyclic owned-object reference") and skipped, so a malformed
    sub-sense loop (or any other self-referential owned chain) cannot cause
    unbounded recursion.

    Never raises: every per-child create/reference/residue failure is
    caught and reported (see `_copy_one_owned_child`/`_apply_child_refs`)
    rather than aborting the rest of the walk.
    """
    visited = resolver_cache.setdefault(_VISITED_KEY, set())
    owner_guid = _references._guid_str(src_owner)
    if owner_guid:
        visited.add(owner_guid)
    try:
        for spec, src_children in _iter_owned_child_specs(
                src_owner, owning_fields):
            for src_child in src_children:
                child_guid = _references._guid_str(src_child)
                if child_guid and child_guid in visited:
                    _report_owned_child_ref_drop(dropped, DroppedItemRecord(
                        owner_kind=spec.owner_class,
                        owner_guid=owner_guid,
                        owner_label=_references._item_label(src_owner),
                        field_name=spec.owning_field,
                        item_name=_references._item_label(src_child),
                        item_guid=child_guid,
                        reason="cyclic owned-object reference",
                    ), ctx)
                    continue
                # Issue #283: apply Preview's owned-child decision. A
                # planned REPORT_DROPPED (cyclic, or OWNER_PLUS_TYPE with
                # no translation type available) stands verbatim; CREATE
                # (or no record -- child Preview never saw) creates.
                planned_child = _planned_hung_record(
                    ctx, owner_guid, spec.owning_field, child_guid)
                if (planned_child is not None
                        and planned_child.action
                        == ReferenceAction.REPORT_DROPPED):
                    _report_owned_child_ref_drop(dropped, DroppedItemRecord(
                        owner_kind=spec.owner_class,
                        owner_guid=owner_guid,
                        owner_label=_references._item_label(src_owner),
                        field_name=spec.owning_field,
                        item_name=_references._item_label(src_child),
                        item_guid=child_guid,
                        reason=(planned_child.reason
                                or "planned REPORT_DROPPED: Preview refusal "
                                   "preserved on Move"),
                    ), ctx)
                    continue
                if spec.owner_class == "LexSense":
                    if __package__:
                        from . import virtual_ordering as _virtual_ordering
                    else:
                        import virtual_ordering as _virtual_ordering  # type: ignore
                    _virtual_ordering.queue_virtual_orderings(
                        "LexSense", src_child, ctx, dropped)
                new_child = _copy_one_owned_child(
                    spec, src_child, new_owner, ctx, tag, resolver_cache, dropped)
                if new_child is not None:
                    walk_owned_children(
                        src_child, new_child, ctx, tag, resolver_cache, dropped)
    finally:
        if owner_guid:
            visited.discard(owner_guid)


# ============================================================================
# T030 (US3, Principle III) -- Preview-mode (read-only) twin of the walk
# ============================================================================
#
# `plan_owned_object_decisions` mirrors `walk_owned_children`'s traversal
# EXACTLY (same `OWNED_OBJECT_MAP` scan, same `owning_fields` filter, same
# cyclic-guard `_VISITED_KEY` stack in `resolver_cache`, same recursive
# re-walk of every created child's own owned collections) but never
# creates anything, never calls a factory, never touches
# GetSyncableProperties/ApplySyncableProperties/apply_residue -- only
# `references.decide_reference`, exactly like
# `categories._plan_entry_reference_decisions`/`_decide_reference_fields`
# already do for top-level entry/sense/allomorph reference fields. This is
# what lets `PlannedAction.reference_decisions` show every owned child
# that WOULD be created (as a `ReferenceAction.CREATE` decision keyed by
# the owning field, e.g. "ExamplesOS") plus that child's own reference-field
# decisions (LINK/CREATE/UPDATE/REPORT_DROPPED) -- BEFORE Move ever writes.

def _decide_owned_child_create(spec, src_child, ctx, child_ref_records):
    """The ONE owned-child CREATE decision (#283): ``(action, reason)``.

    Every owned child is CREATE except OWNER_PLUS_TYPE (CmTranslation),
    whose factory needs a resolved type BEFORE create: type resolves ->
    CREATE; type unresolved but a fallback type exists in target ->
    CREATE with the substitution named (Move's FIX-2 policy, decided
    here once); no type available at all -> REPORT_DROPPED, and Move
    skips the child applying this record instead of re-deciding."""
    if spec.create_kind != OwnedCreateKind.OWNER_PLUS_TYPE or not spec.type_ref_field:
        return ReferenceAction.CREATE, ""
    type_spec = next(
        (r for r in spec.child_refs if r.field_name == spec.type_ref_field),
        None)
    source_type_item = (
        getattr(src_child, spec.type_ref_field, None)
        if type_spec is not None else None)
    if source_type_item is not None:
        type_records = [r for r in child_ref_records
                        if r.field_name == spec.type_ref_field]
        if type_records and type_records[0].action != ReferenceAction.REPORT_DROPPED:
            return ReferenceAction.CREATE, ""
    fallback = _first_available_item(
        type_spec.target_list_path(ctx.target_handle)
        if type_spec is not None else None)
    if fallback is not None:
        return (ReferenceAction.CREATE,
                "translation type unresolved; substituted "
                f"{_references._item_label(fallback) or repr(fallback)}")
    return (ReferenceAction.REPORT_DROPPED,
            "no translation type available in target")


def _plan_child_ref_decisions(child_refs, src_child, ctx, resolver_cache, dropped) -> list:
    """Read-only twin of `_apply_child_refs`: `decide_reference` ONLY (never
    `apply_reference`, never a `.Create()`/`.Add()`) over every `child_refs`
    `ReferenceFieldSpec` for one not-yet-created owned child. Returns a list
    of `ReferenceDecisionRecord` (one per resolved item) and appends any
    `DroppedItemRecord` to `dropped` -- same enrichment/dedup as the write
    path (`_enrich`/`_append_dropped`), just never writing anything."""
    if not child_refs:
        return []
    target = ctx.target_handle
    source = ctx.source_handle
    owner_guid = _references._guid_str(src_child)
    owner_label = _references._item_label(src_child)
    records: list = []
    for spec in child_refs:
        for item in _iter_ref_items(spec, src_child):
            decision = _references.decide_reference(
                item, target, spec, resolver_cache, source=source,
                owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
                context=ctx)  # #286: ws_map for relocation prediction
            if decision is None:
                continue
            src_item = decision.source_item
            records.append(ReferenceDecisionRecord(
                owner_kind=spec.owner_class,
                owner_guid=owner_guid,
                field_name=spec.field_name,
                action=decision.action,
                item_name=_references._item_label(src_item) if src_item is not None else "",
                item_guid=_references._guid_str(src_item) if src_item is not None else "",
                planned=bool(getattr(decision, "planned", False)),
                # Issue #287: Move applies this record, not a re-decision.
                target_guid=(_references._guid_str(decision.target_item)
                             if getattr(decision, "target_item", None) is not None
                             else ""),
                reason=(getattr(getattr(decision, "dropped", None), "reason", "")
                        or ""),
            ))
    return records


def _plan_full_sense_reference_decisions(owner_class, src_child, ctx, resolver_cache,
                                          dropped) -> tuple:
    """Read-only twin of `_apply_full_sense_reference_fields`: give a
    not-yet-created sub-sense the SAME Preview treatment a top-level sense
    gets, by reusing `categories._decide_reference_fields` -- the SAME
    read-only function `categories._plan_entry_reference_decisions` calls
    for every top-level sense -- rather than duplicating its decide loop.

    Lazy import for the same reason `_apply_full_sense_reference_fields`
    already documents: `categories.py` is the one importing `owned.py` at
    call time for T030's wiring, so this reverse (owned -> categories) import
    must stay deferred to call time to avoid a module-load-order cycle."""
    try:
        _categories = _lazy_import_categories()
    except ImportError as exc:  # pragma: no cover -- categories.py is always present
        _log.warning(
            "owned._plan_full_sense_reference_decisions: could not import "
            "categories.py -- skipping the full %s reference-decision "
            "preview for a recursively-planned sub-sense: %s", owner_class, exc,
        )
        _report_subsense_categories_import_failed(
            src_child, owner_class, dropped, ctx)
        return ()
    owner_guid = _references._guid_str(src_child)
    records = list(_categories._decide_reference_fields(
        owner_class, owner_guid, src_child, ctx.target_handle, resolver_cache,
        dropped, source=ctx.source_handle, context=ctx,
    ))
    # Issue #136: Preview twin of the three extra calls the Move twin makes
    # (same calls top-level senses get in `_plan_entry_reference_decisions`).
    records.extend(_categories._resolve_sense_appendixes(
        src_child, None, ctx.target_handle, dropped))
    records.extend(_categories._resolve_sense_thesaurus_items(
        src_child, None, ctx.target_handle, resolver_cache, dropped,
        tag=None, ws_map=None, source=ctx.source_handle))
    _categories._report_dropped_sense_scope_gaps(src_child, dropped)
    try:
        _pictures = _lazy_import_pictures()
    except ImportError as exc:  # pragma: no cover
        _log.warning(
            "owned._plan_full_sense_reference_decisions: could not import "
            "pictures.py -- skipping sense-picture preview for a "
            "recursively-planned sub-sense (%s): %s", owner_class, exc,
        )
        _report_subsense_pictures_import_failed(
            src_child, owner_class, dropped, ctx)
        return tuple(records)
    records.extend(_pictures.plan_sense_picture_decisions(
        src_child, ctx, resolver_cache, dropped))
    return tuple(records)


def plan_owned_object_decisions(src_owner, ctx, resolver_cache, dropped,
                                owning_fields=None) -> tuple:
    """T030 (US3, Principle III) -- read-only twin of `walk_owned_children`:
    for every `OWNED_OBJECT_MAP` spec applicable to `src_owner` (same
    `owning_fields` filter semantics as `walk_owned_children` -- see its
    docstring for why the entry-level call needs one), produce a
    `ReferenceDecisionRecord` for each owned child that WOULD be created
    (`action=ReferenceAction.CREATE`, `field_name=spec.owning_field`) plus
    that child's own `child_refs` decisions
    (`_plan_child_ref_decisions`) and, for `spec.recurse` sub-senses, the
    full top-level-sense reference-decision preview
    (`_plan_full_sense_reference_decisions`). Recurses into every planned
    child's OWN owned collections afterward, unconditionally -- mirroring
    `walk_owned_children`'s unconditional re-walk (the `recurse` flag only
    gates the EXTRA full-sense-decision pass, not the owned-collection
    recursion itself).

    Never creates anything, never calls a factory, never mutates the
    target -- Principle III: every decision surfaced here must be knowable
    from `decide_reference` alone, before Move ever writes.

    Cyclic guard: shares the SAME `_VISITED_KEY` stack in `resolver_cache`
    `walk_owned_children` maintains, so a Preview pass over cyclic/
    self-referential owned data terminates exactly like the write pass
    does (one `DroppedItemRecord`, reason "cyclic owned-object reference",
    per re-entered GUID) -- this is a *different* resolver_cache instance
    per plan-vs-move pass in production (Preview's own cache vs. Move's
    own cache, per `preview.build_run_plan`/`transfer.execute`), so this
    call's visited-stack bookkeeping never collides with the real write
    pass's.
    """
    visited = resolver_cache.setdefault(_VISITED_KEY, set())
    owner_guid = _references._guid_str(src_owner)
    records: list = []
    if owner_guid:
        visited.add(owner_guid)
    try:
        for spec, src_children in _iter_owned_child_specs(
                src_owner, owning_fields):
            for src_child in src_children:
                child_guid = _references._guid_str(src_child)
                if child_guid and child_guid in visited:
                    _report_owned_plan_drop(dropped, DroppedItemRecord(
                        owner_kind=spec.owner_class,
                        owner_guid=owner_guid,
                        owner_label=_references._item_label(src_owner),
                        field_name=spec.owning_field,
                        item_name=_references._item_label(src_child),
                        item_guid=child_guid,
                        reason="cyclic owned-object reference",
                    ), ctx)
                    records.append(ReferenceDecisionRecord(
                        owner_kind=spec.owner_class,
                        owner_guid=owner_guid,
                        field_name=spec.owning_field,
                        action=ReferenceAction.REPORT_DROPPED,
                        item_name=_references._item_label(src_child),
                        item_guid=child_guid,
                        reason="cyclic owned-object reference",
                    ))
                    continue
                if spec.owner_class == "LexSense":
                    if __package__:
                        from . import virtual_ordering as _virtual_ordering
                    else:
                        import virtual_ordering as _virtual_ordering  # type: ignore
                    _virtual_ordering.queue_virtual_orderings(
                        "LexSense", src_child, ctx, dropped)
                child_ref_records = _plan_child_ref_decisions(
                    spec.child_refs, src_child, ctx, resolver_cache, dropped)
                child_action, child_reason = _decide_owned_child_create(
                    spec, src_child, ctx, child_ref_records)
                records.append(ReferenceDecisionRecord(
                    owner_kind=spec.owner_class,
                    owner_guid=owner_guid,
                    field_name=spec.owning_field,
                    action=child_action,
                    item_name=_references._item_label(src_child),
                    item_guid=child_guid,
                    reason=child_reason,
                ))
                _custom_values().fill(
                    ctx, _child_class_name(spec.factory), src_child, None,
                    dropped, child_guid, _references._item_label(src_child))
                _report_missing_translation_types(
                    src_child, ctx.target_handle, dropped, ctx)
                records.extend(child_ref_records)
                if spec.recurse:
                    records.extend(_plan_full_sense_reference_decisions(
                        _child_class_name(spec.factory), src_child, ctx,
                        resolver_cache, dropped))
                    # QC P1 fix (feature 024, FR-009 accuracy gap): register
                    # the planned sub-sense into `ctx._copy_set` (Preview's
                    # `True` placeholder-marker convention -- no real target
                    # object exists yet), symmetric with the Move-mode
                    # registration immediately above and with
                    # `categories.py`'s top-level entry/sense registration.
                    # Feature 024 (single-final-pass redesign): the
                    # lexical-relation discovery wrapper that used to run
                    # right after this registration is removed --
                    # `categories.plan_all_lexical_relations`'s single final
                    # pass (the sole lexrel path) covers this sub-sense
                    # once, later, over the complete copy_set instead.
                    _register_copy_set(ctx, child_guid, True)
                # Recurse into this child's OWN owned collections regardless
                # of `spec.recurse` (mirrors `walk_owned_children`'s
                # unconditional re-walk one call above).
                records.extend(plan_owned_object_decisions(
                    src_child, ctx, resolver_cache, dropped))
    finally:
        if owner_guid:
            visited.discard(owner_guid)
    return tuple(records)


# ============================================================================
# T029 (US3, FR-009a) -- reproduce_allomorph_hung_data
# ============================================================================
#
# Contract: contracts/owned-object-walk.md `reproduce_allomorph_hung_data`;
# research.md R6. Covers three allomorph-hung fields NOT handled by the
# generic `references.decide_reference`/`apply_reference` dispatch (they are
# explicitly excluded there via `categories._MOFORM_DEFERRED_FIELDS`):
#
# - `PhoneEnvRC`: `lp.PhonologicalDataOA.EnvironmentsOS` is a flat OWNED
#   SEQUENCE, not an `ICmPossibilityList` -- link by GUID if present in the
#   target, REPORT_DROPPED if absent, NEVER create an environment (contract
#   non-goal; environments are their own transferable category,
#   `GrammarCategory.PH_ENVIRONMENT`).
# - `StemNameRA`: `IPartOfSpeech.StemNamesOC` is scoped PER-POS, not a single
#   global list -- resolve the owning POS first (`categories._resolve_target_pos`,
#   the same owner-POS-lookup idiom `categories.stem_names_execute_action`
#   already uses), then search that POS's own `StemNamesOC` by GUID.
# - APRs (`IMoAlloAdhocProhib`, owned by
#   `LangProject.MorphologicalDataOA.AdhocCoProhibitionsOC`): discover every
#   source APR whose `FirstAllomorphRA`/`RestOfAllosRS`/`AllomorphsRS`
#   references the allomorph currently being copied; reproduce ONLY when
#   every one of an APR's members is in the run's copy set (mirrors FR-008's
#   lexical-relation partial-member rule), else report each missing member
#   (reason "member not in copy set") and do NOT create the APR at all.
#
# Copy-set convention: `ctx._copy_set` is a per-run ``dict[str_guid,
# already_copied_target_object]`` (Move mode) or ``dict[str_guid, True]``
# (Preview mode, no real target object exists yet) threaded onto `ctx` the
# same way `_dropped`/`_resolver_cache` already are (`preview.build_run_plan`
# / `transfer.execute`). The caller (`categories.py._walk_entry_allomorphs`/
# `_plan_entry_reference_decisions`) is responsible for recording the
# allomorph CURRENTLY being processed into `ctx._copy_set` *before* calling
# into this section -- every fixture/call site here assumes the current
# allomorph's own GUID is already a copy-set member.

_APR_REPRODUCED_KEY = "__owned_apr_reproduced_guids__"
_APR_PLANNED_KEY = "__owned_apr_planned_guids__"
_APR_PENDING_KEY = "__owned_apr_pending_planned__"


def _get_copy_set(ctx) -> dict:
    """Per-run copy-set dict (see module-level convention above), tolerating
    a `ctx` that hasn't had `_copy_set` threaded onto it yet (defaults to an
    empty, throwaway dict -- matches `_get_resolver_cache`'s posture)."""
    copy_set = getattr(ctx, "_copy_set", None)
    if copy_set is None:
        copy_set = {}
    return copy_set


def _target_phonological_environments(target) -> list:
    """`lp.PhonologicalDataOA.EnvironmentsOS` -- a flat owned SEQUENCE, NOT
    an `ICmPossibilityList` (no `PossibilitiesOS` nesting). Deliberately
    does NOT route through `references._find_in_possibility_list` (contract:
    "do NOT use the generic possibility resolver" for this field)."""
    try:
        return list(target.Cache.LangProject.PhonologicalDataOA.EnvironmentsOS or [])
    except (AttributeError, TypeError):
        return []


# ============================================================================
# Issue #283 -- decide each hung field ONCE; Move applies the decision
# ============================================================================
#
# Each allomorph-hung field used to be implemented twice: a Preview twin
# deciding LINK/CREATE/REPORT_DROPPED and a Move twin re-deciding the same
# question before writing. The twins diverged repeatedly (see the T094 /
# #146 / #172 notes in the legs below). Now each field has ONE decision
# core (`_decide_*`) that both twins call, the Preview twin records its
# decision (including REPORT_DROPPED, with the reason) on the plan, and
# the Move twin first consults that planned record (`_planned_hung_record`,
# the #287 index on the run context): a planned refusal is re-emitted
# verbatim and never reopened by a target that changed since Preview, and
# a planned LINK whose target vanished is reported as a stale plan rather
# than silently re-decided. With no planned record (owner never planned),
# Move applies the shared core's fresh decision -- Preview decided
# nothing, so nothing is reopened. Copying content still reads the source;
# only the DECISION is planned.

def _planned_hung_record(ctx, owner_guid, field_name, item_guid):
    """Preview's planned record for one hung-field item, or None (#283/#287)."""
    index = getattr(ctx, "_planned_reference_decisions", None)
    if not index or not item_guid:
        return None
    return index.get(((owner_guid or "").lower(), field_name,
                      (item_guid or "").lower()))


def _hung_record(owner_kind, owner_guid, field_name, action, src_item,
                 target_item=None, reason=""):
    """One hung-field decision record, carrying what Move needs to apply
    it without re-deciding (target GUID + refusal reason, #287)."""
    return ReferenceDecisionRecord(
        owner_kind=owner_kind, owner_guid=owner_guid, field_name=field_name,
        action=action,
        item_name=_references._item_label(src_item) if src_item is not None else "",
        item_guid=_references._guid_str(src_item) if src_item is not None else "",
        target_guid=(_references._guid_str(target_item)
                     if target_item is not None else ""),
        reason=reason,
    )


def _decide_env_links(src_envs, ctx):
    """The ONE PhoneEnvRC/PositionRS decision: ``[(src_env, target_env|None)]``
    in source order, resolving against the target's flat environment list
    by GUID. Never creates an environment (contract non-goal)."""
    target_envs = _target_phonological_environments(getattr(ctx, "target_handle", None))
    return [
        (src_env, next(
            (e for e in target_envs
             if _references._guid_str(e) == _references._guid_str(src_env)),
            None))
        for src_env in src_envs
    ]


def _apply_env_decisions(decisions, new_coll, ctx, dropped, *, owner_kind,
                         owner_guid, owner_label, field_name, absent_reason):
    """Move leg shared by PhoneEnvRC/PositionRS: apply each planned (or
    freshly decided) env decision -- link, or report the refusal."""
    for src_env, target_env in decisions:
        env_guid = _references._guid_str(src_env)
        planned = _planned_hung_record(ctx, owner_guid, field_name, env_guid)
        if planned is not None and planned.action == ReferenceAction.REPORT_DROPPED:
            _append_owned_drop(dropped, DroppedItemRecord(
                owner_kind=owner_kind, owner_guid=owner_guid,
                owner_label=owner_label, field_name=field_name,
                item_name=_references._item_label(src_env),
                item_guid=env_guid,
                reason=planned.reason or absent_reason(src_env),
            ), ctx)
            continue
        if target_env is not None:
            _link_resolved_item(
                dropped, new_coll, target_env, src_env,
                owner_kind=owner_kind, owner_guid=owner_guid,
                owner_label=owner_label, field_name=field_name, ctx=ctx)
            continue
        reason = absent_reason(src_env)
        if planned is not None and planned.action == ReferenceAction.LINK:
            reason = (f"planned LINK target absent at Move time; {reason} "
                      "(stale plan -- re-run Preview)")
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind=owner_kind, owner_guid=owner_guid,
            owner_label=owner_label, field_name=field_name,
            item_name=_references._item_label(src_env),
            item_guid=env_guid, reason=reason,
        ), ctx)


def _plan_env_decisions(decisions, ctx, dropped, *, owner_kind, owner_guid,
                        owner_label, field_name, absent_reason):
    """Preview leg shared by PhoneEnvRC/PositionRS: record each decision
    (LINK or REPORT_DROPPED-with-reason) and report each refusal."""
    records = []
    for src_env, target_env in decisions:
        if target_env is not None:
            records.append(_hung_record(
                owner_kind, owner_guid, field_name, ReferenceAction.LINK,
                src_env, target_env))
            continue
        reason = absent_reason(src_env)
        records.append(_hung_record(
            owner_kind, owner_guid, field_name,
            ReferenceAction.REPORT_DROPPED, src_env, reason=reason))
        _report_owned_plan_drop(dropped, DroppedItemRecord(
            owner_kind=owner_kind, owner_guid=owner_guid,
            owner_label=owner_label, field_name=field_name,
            item_name=_references._item_label(src_env),
            item_guid=_references._guid_str(src_env), reason=reason,
        ), ctx)
    return records


def _link_resolved_item(dropped, coll, target_item, src_item, *, owner_kind,
                        owner_guid, owner_label, field_name, ctx=None) -> None:
    """`coll.Add(target_item)` with read-back; report failures (#316, #851).

    `coll` may be None (the new object does not expose the field). The catch is
    broad because a live LCM failure is a .NET exception, not an
    `AttributeError`/`TypeError`. A non-raising Add that does not change
    membership is `WRITE_FAILED` (never-silent parity with grammar paths);
    already-present is idempotent success."""
    item_guid = (_references._guid_str(src_item)
                 or _references._guid_str(target_item))
    try:
        if coll is None:
            raise ValueError("the target object does not expose this collection")
        ok, detail = _verified_write.verified_add(
            coll, target_item, item_guid=item_guid, label=field_name,
            catch=(Exception,), skip_if_present=True, log=_log)
        if ok:
            return
        # Silent no-op / unreadable read-back is WRITE_FAILED; an Add that
        # raised keeps the plain "write failed: Type: msg" reason (#851).
        silent = ("returned normally" in detail
                  or detail.startswith("read-back raised"))
        if "returned normally" in detail:
            detail = ("Add returned normally but the item is absent from "
                      "the collection on read-back")
        _drop_failed_write(dropped, RuntimeError(detail), src_item,
                           owner_kind=owner_kind, owner_guid=owner_guid,
                           owner_label=owner_label, field_name=field_name,
                           ctx=ctx, write_failed=silent)
    except Exception as exc:  # noqa: BLE001 -- reported, never silent
        _drop_failed_write(dropped, exc, src_item, owner_kind=owner_kind,
                           owner_guid=owner_guid, owner_label=owner_label,
                           field_name=field_name, ctx=ctx)


def _drop_failed_write(dropped, exc, src_item, *, owner_kind, owner_guid,
                       owner_label, field_name, ctx=None,
                       write_failed: bool = False) -> None:
    """Report one item that resolved in the target but could not be written."""
    _log.warning("owned: %s write failed for %s %s: %s", field_name, owner_kind,
                 owner_guid, exc, exc_info=True)
    text = (str(exc).strip().splitlines() or [""])[0].strip()
    if write_failed:
        reason = f"WRITE_FAILED: {text}"
    else:
        reason = f"write failed: {type(exc).__name__}: {text}"
    _append_owned_drop(dropped, DroppedItemRecord(
        owner_kind=owner_kind, owner_guid=owner_guid, owner_label=owner_label,
        field_name=field_name, item_name=_references._item_label(src_item),
        item_guid=_references._guid_str(src_item),
        reason=reason), ctx)



def _reproduce_phone_env_rc(src_allo, new_allo, ctx, dropped) -> None:
    """Link each of `src_allo.PhoneEnvRC`'s members to its target-project
    counterpart by GUID, or report it dropped -- never creates an
    environment (contract non-goal). Issue #283: applies the ONE
    `_decide_env_links` decision (and Preview's planned record when the
    run context carries one) instead of re-deciding in a Move twin."""
    src_allo = _cast_allomorph_for_hung_data(src_allo)
    new_allo = _cast_allomorph_for_hung_data(new_allo)
    src_envs = list(getattr(src_allo, "PhoneEnvRC", None) or [])
    if not src_envs:
        return
    _apply_env_decisions(
        _decide_env_links(src_envs, ctx),
        getattr(new_allo, "PhoneEnvRC", None), ctx, dropped,
        owner_kind="MoForm", owner_guid=_references._guid_str(src_allo),
        owner_label=_references._item_label(src_allo),
        field_name="PhoneEnvRC",
        absent_reason=lambda e: (
            f"environment {_references._item_label(e) or _references._guid_str(e)}"
            " not present in target"),
    )


def _owner_of(obj):
    """Best-effort owning object for `obj` -- casts via a real
    `ICmObject(obj).Owner` when a live LCM host is available (mirrors
    `categories.py`'s repeated "raw .Owner on source object returns
    ICmObjectOrId" cast comment), falling back to a plain
    `getattr(obj, "Owner", None)` for host-free fakes that set `.Owner`
    directly (this module's own unit tests)."""
    try:
        from SIL.LCModel import ICmObject
        return ICmObject(obj).Owner
    except Exception:
        return getattr(obj, "Owner", None)


def _resolve_target_pos_by_guid(target, pos_guid: str, *, src_pos=None,
                                source_handle=None):
    """#284 load-order wrapper around `categories._resolve_target_pos`.

    Same owner-POS-lookup idiom `categories.stem_names_execute_action`
    already uses -- lazy import for the same load-order reason every other
    `owned.py` -> `categories.py` call already documents.

    T094: the function NAME still says "by guid" and the identity scan is
    still authoritative, but a GUID is no longer sufficient. Once T091 lets
    the planner reuse a same-named destination category, the reused
    category's destination GUID is not its source GUID, so a GUID-only
    lookup answers "absent" for a category that is present under another
    identity. `src_pos` and `source_handle` are keyword-only and default to
    None, mirroring `_resolve_target_pos`'s own opt-in shape, so this
    module's own unit fakes keep the pre-038 answer unless they opt in.
    """
    if not pos_guid:
        return None
    try:
        if __package__:
            from . import categories as _categories
        else:
            import categories as _categories  # type: ignore
    except ImportError:  # pragma: no cover -- categories.py is always present
        return None
    return _categories._resolve_target_pos(
        target, pos_guid, src_pos=src_pos, source_handle=source_handle)



def _decide_stem_name_ra(src_allo, ctx):
    """The ONE StemNameRA decision (#283): ``(src_sn, target_sn, reason)``
    -- resolve against the OWNING POS's own `StemNamesOC` in the target
    (POS-scoped, not a single global list), REPORT-only when unresolvable
    (no StemName is ever created here). ``src_sn`` is None when the source
    field is unset (no decision to make)."""
    src_sn = getattr(_cast_allomorph_for_hung_data(src_allo), "StemNameRA", None)
    if src_sn is None:
        return None, None, ""
    sn_guid = _references._guid_str(src_sn)
    src_pos = _owner_of(src_sn)
    pos_guid = _references._guid_str(src_pos) if src_pos is not None else ""
    # T094: `_owner_of` returns a base-typed `ICmObject.Owner`, so the owning
    # category is passed on for the natural key and cast where the key is
    # computed -- identity first, always.
    target_pos = _resolve_target_pos_by_guid(
        getattr(ctx, "target_handle", None), pos_guid, src_pos=src_pos,
        source_handle=getattr(ctx, "source_handle", None))
    if target_pos is not None:
        for sn in getattr(target_pos, "StemNamesOC", None) or []:
            if _references._guid_str(sn) == sn_guid:
                return src_sn, sn, ""
        return src_sn, None, "stem name not found in target POS's StemNamesOC"
    return src_sn, None, "stem name's owning POS not resolvable in target"


def _reproduce_stem_name_ra(src_allo, new_allo, ctx, dropped) -> None:
    """Move leg of StemNameRA (#283): apply the ONE `_decide_stem_name_ra`
    decision (and Preview's planned record when present)."""
    src_allo = _cast_allomorph_for_hung_data(src_allo)
    new_allo = _cast_allomorph_for_hung_data(new_allo)
    src_sn, target_sn, reason = _decide_stem_name_ra(src_allo, ctx)
    if src_sn is None:
        return
    owner_guid = _references._guid_str(src_allo)
    owner_label = _references._item_label(src_allo)
    sn_guid = _references._guid_str(src_sn)
    planned = _planned_hung_record(ctx, owner_guid, "StemNameRA", sn_guid)
    if planned is not None and planned.action == ReferenceAction.REPORT_DROPPED:
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoForm", owner_guid=owner_guid,
            owner_label=owner_label, field_name="StemNameRA",
            item_name=_references._item_label(src_sn), item_guid=sn_guid,
            reason=planned.reason or reason,
        ), ctx)
        return
    if target_sn is not None:
        if __package__:
            from . import categories as _categories
        else:
            import categories as _categories  # type: ignore
        _categories._try_wire_allomorph_stem_name_ra(
            new_allo, target_sn, sn_guid,
            owner_guid=owner_guid, src_allo=src_allo, dropped=dropped)
        return
    if planned is not None and planned.action == ReferenceAction.LINK:
        reason = (f"planned LINK target absent at Move time; {reason} "
                  "(stale plan -- re-run Preview)")
    _append_owned_drop(dropped, DroppedItemRecord(
        owner_kind="MoForm", owner_guid=owner_guid,
        owner_label=owner_label, field_name="StemNameRA",
        item_name=_references._item_label(src_sn), item_guid=sn_guid,
        reason=reason,
    ), ctx)


def _apr_member_fields(apr) -> list:
    """``[(field_name, member), ...]`` over one APR's three member fields,
    in a fixed, deterministic order (FirstAllomorphRA, then RestOfAllosRS,
    then AllomorphsRS members) -- used both to check copy-set membership and
    to decide which field name a "member not in copy set" report is filed
    under (the first field the missing member is found in)."""
    apr = _categories()._cast_rule_concrete(apr)
    fields: list = []
    first = getattr(apr, "FirstAllomorphRA", None)
    if first is not None:
        fields.append(("FirstAllomorphRA", first))
    for m in getattr(apr, "RestOfAllosRS", None) or []:
        fields.append(("RestOfAllosRS", m))
    for m in getattr(apr, "AllomorphsRS", None) or []:
        fields.append(("AllomorphsRS", m))
    return fields


def _source_aprs(source) -> list:
    try:
        return list(
            source.Cache.LangProject.MorphologicalDataOA.AdhocCoProhibitionsOC or [])
    except (AttributeError, TypeError):
        return []


def _reproduce_aprs_for_allomorph(src_allo, ctx, tag, resolver_cache, dropped) -> None:
    """Discover every source APR referencing `src_allo`, then reproduce it
    (via `IMoAlloAdhocProhibFactory.Create(guid)` + manual
    `AdhocCoProhibitionsOC.Add` -- the same UNOWNED-then-add shape
    `OwnedCreateKind.UNOWNED_THEN_ADD` models, applied directly here since
    the owner is `LangProject.MorphologicalDataOA`, not a per-child
    `OwnedObjectSpec` row) ONLY when every one of its members is already in
    the run's copy set (``ctx._copy_set``) -- else reports each missing
    member and creates nothing.

    Dedup (guard against reproducing the same APR twice): once an APR has
    actually been created this run, its GUID is recorded in
    `resolver_cache[_APR_REPRODUCED_KEY]` so a later call (e.g. for the
    APR's OTHER allomorph member, processed afterward in the same run) skips
    it. A DROP is deliberately NOT recorded there -- `_append_dropped`'s own
    (owner_guid, field_name, item_guid) dedup already collapses a repeat
    report for the same still-missing member, while leaving room for a later
    call (once the missing member finally IS copied) to succeed.

    P1-A fix: because that later call re-evaluates the SAME apr_guid against
    a CURRENT (grown) copy_set, `_reproduce_one_apr` wipes any of ITS OWN
    prior member-level "not in copy set" `DroppedItemRecord`s before
    re-checking -- otherwise a false-negative drop from an earlier,
    incomplete call would survive alongside the APR this later call actually
    reproduces (mirrors `categories._evaluate_lexical_relation`'s upfront
    scoped wipe, categories.py:3578-3582)."""
    source = ctx.source_handle
    target = ctx.target_handle
    src_guid = _references._guid_str(src_allo)
    if not src_guid:
        return
    reproduced_guids = resolver_cache.setdefault(_APR_REPRODUCED_KEY, set())
    copy_set = _get_copy_set(ctx)
    for src_apr in _source_aprs(source):
        apr_guid = _references._guid_str(src_apr)
        if not apr_guid or apr_guid in reproduced_guids:
            continue
        member_fields = _apr_member_fields(src_apr)
        if not any(_references._guid_str(m) == src_guid for _, m in member_fields):
            continue
        planned = _planned_hung_record(
            ctx, apr_guid, "AdhocCoProhibitionsOC", apr_guid)
        if planned is not None and planned.action == ReferenceAction.CREATE:
            # Issue #283: apply Preview's decision. Wire exactly the
            # recorded members; defer (no drop yet) until the growing
            # copy set contains every one -- flush_pending_aprs settles
            # it after the leaf walk.
            by_guid = {_references._guid_str(m): m for _, m in member_fields}
            decided = [
                (field_name, by_guid[member_guid])
                for field_name, member_guid in (planned.members or ())
                if member_guid in by_guid]
            missing_guids = [
                member_guid for _f, member_guid in (planned.members or ())
                if member_guid not in by_guid
                or member_guid not in copy_set]
            if missing_guids:
                pending = resolver_cache.setdefault(_APR_PENDING_KEY, {})
                pending[apr_guid] = (src_apr, decided, tuple(planned.members or ()))
                continue
            _reproduce_one_apr(
                src_apr, apr_guid, decided, ctx, tag, copy_set, dropped,
                reproduced_guids)
            continue
        _reproduce_one_apr(
            src_apr, apr_guid, member_fields, ctx, tag, copy_set, dropped,
            reproduced_guids)


_APR_MEMBER_FIELD_NAMES = ("FirstAllomorphRA", "RestOfAllosRS", "AllomorphsRS")


def _wipe_stale_apr_dropped_records(dropped, apr_guid) -> None:
    """Shared by Move's `_reproduce_one_apr` and Preview's
    `_plan_aprs_for_allomorph_decisions` (mirrors
    categories._evaluate_lexical_relation's upfront wipe, categories.py:3578-
    3582): every call for a given `apr_guid` is a fresh, AUTHORITATIVE re-
    evaluation of the source APR against the CURRENT copy_set -- the growing
    copy_set means an earlier "member not in copy set" DroppedItemRecord this
    SAME apr_guid left behind can be stale by the time a later allomorph's
    copy makes every member present. Wipe those member-level records before
    re-deriving what is currently true, rather than leaving a now-false drop
    sitting in the report alongside an APR that WAS reproduced/planned.

    Scope is deliberately narrow: only records owned by this exact
    `apr_guid` whose `field_name` is one of `_APR_MEMBER_FIELD_NAMES` are
    removed; genuine still-true drops are re-appended by the caller
    immediately afterward."""
    if not apr_guid or dropped is None:
        return
    dropped[:] = [
        r for r in dropped
        if not (r.owner_guid == apr_guid and r.field_name in _APR_MEMBER_FIELD_NAMES)
    ]


def _decide_apr_members(member_fields, copy_set):
    """The ONE APR copy-set gate decision (#283):
    ``(all_present, [(field_name, member), ...missing])`` -- missing
    members deduped by GUID, first field wins. Both the Preview twin and
    the Move leg call this; they differ only in how they report/apply.

    Issue #283: the gate reads a copy set that GROWS during the run, so
    a planned CREATE is DEFERRED until every recorded member is copied
    (`_reproduce_aprs_for_allomorph` registers it pending;
    `flush_pending_aprs` settles it after the leaf walk, reporting any
    member that never arrived). The record carries its members, so the
    gate at flush time checks Preview's member set, not a re-walk."""
    missing = []
    missing_seen: set = set()
    all_present = True
    for field_name, member in member_fields:
        m_guid = _references._guid_str(member)
        if m_guid and m_guid in copy_set:
            continue
        all_present = False
        if m_guid and m_guid not in missing_seen:
            missing_seen.add(m_guid)
            missing.append((field_name, member))
    return all_present, missing


def _reproduce_one_apr(src_apr, apr_guid, member_fields, ctx, tag, copy_set,
                        dropped, reproduced_guids) -> None:
    src_apr = _categories()._cast_rule_concrete(src_apr)
    _wipe_stale_apr_dropped_records(dropped, apr_guid)

    all_present, missing = _decide_apr_members(member_fields, copy_set)
    for field_name, member in missing:
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAlloAdhocProhib",
            owner_guid=apr_guid,
            owner_label="",
            field_name=field_name,
            item_name=_references._item_label(member),
            item_guid=_references._guid_str(member),
            reason="member not in copy set",
        ), ctx)
    if not all_present:
        return

    target = ctx.target_handle
    try:
        factory = _get_owned_factory(target, "IMoAlloAdhocProhibFactory")
        new_apr = factory.Create(_guid_for_create(apr_guid))
        oc = target.Cache.LangProject.MorphologicalDataOA.AdhocCoProhibitionsOC
    except Exception as exc:
        _log.warning(
            "owned._reproduce_one_apr: create failed for APR %s: %s",
            apr_guid, exc, exc_info=True,
        )
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAlloAdhocProhib",
            owner_guid=apr_guid,
            owner_label="",
            field_name="AdhocCoProhibitionsOC",
            item_name="",
            item_guid=apr_guid,
            reason=f"create failed: {exc}",
        ), ctx)
        return

    # R6 verified write (#863): silent Add no-op is WRITE_FAILED, an Add
    # that raised (and did not land) keeps its own reason; either way the
    # APR is not reproduced and its members are not wired onto an orphan.
    ok, detail = _verified_write.verified_add(
        oc, new_apr,
        item_guid=_references._guid_str(new_apr) or apr_guid,
        label="AdhocCoProhibitionsOC", catch=(Exception,), log=_log)
    if not ok:
        if "returned normally" in detail:
            detail = ("Add returned normally but APR absent from "
                      "AdhocCoProhibitionsOC on read-back")
            reason = f"WRITE_FAILED: {detail}"
        elif detail.startswith("read-back raised"):
            reason = f"WRITE_FAILED: {detail}"
        else:
            reason = f"AdhocCoProhibitionsOC.Add failed: {detail}"
        _log.warning(
            "owned._reproduce_one_apr: attach failed for APR %s: %s",
            apr_guid, detail,
        )
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAlloAdhocProhib",
            owner_guid=apr_guid,
            owner_label="",
            field_name="AdhocCoProhibitionsOC",
            item_name="",
            item_guid=apr_guid,
            reason=reason,
        ), ctx)
        return

    # Issue #283: wire exactly the decided member set (`member_fields` --
    # Preview's recorded members on the planned path), not a source re-walk.
    first = next((m for f, m in member_fields if f == "FirstAllomorphRA"), None)
    if first is not None:
        try:
            _verified_write.verified_setattr_or_raise(
                new_apr, "FirstAllomorphRA",
                copy_set.get(_references._guid_str(first)), log=_log)
        except Exception as exc:  # noqa: BLE001 -- reported, never silent
            _drop_failed_write(
                dropped, exc, first, owner_kind="MoAlloAdhocProhib",
                owner_guid=apr_guid, owner_label="", field_name="FirstAllomorphRA",
                ctx=ctx)
    for m in [m for f, m in member_fields if f == "RestOfAllosRS"]:
        copied = copy_set.get(_references._guid_str(m))
        if copied is not None:
            _link_resolved_item(
                dropped, getattr(new_apr, "RestOfAllosRS", None), copied, m,
                owner_kind="MoAlloAdhocProhib", owner_guid=apr_guid, owner_label="",
                field_name="RestOfAllosRS", ctx=ctx)
    for m in [m for f, m in member_fields if f == "AllomorphsRS"]:
        copied = copy_set.get(_references._guid_str(m))
        if copied is not None:
            _link_resolved_item(
                dropped, getattr(new_apr, "AllomorphsRS", None), copied, m,
                owner_kind="MoAlloAdhocProhib", owner_guid=apr_guid, owner_label="",
                field_name="AllomorphsRS", ctx=ctx)

    try:
        ws = getattr(getattr(target, "Cache", None), "DefaultAnalWs", None)
        if __package__:
            from .residue import apply_residue as _apply_residue
        else:
            from residue import apply_residue as _apply_residue  # type: ignore
        _apply_residue(new_apr, ws, tag, class_name="MoAlloAdhocProhib")
    except (AttributeError, TypeError):
        pass

    reproduced_guids.add(apr_guid)


def flush_pending_aprs(ctx, tag, resolver_cache, dropped) -> None:
    """Settle planned-CREATE APRs deferred by the growing copy set (#283).

    Called once after the leaf walk (`transfer.execute`, copy set settled):
    a pending APR whose recorded members are now all copied is created and
    wired with exactly those members; one with a member that never arrived
    reports each missing member ("member not in copy set") and creates
    nothing -- the planned decision is applied, never silently dropped
    and never re-decided against a changed source member set."""
    pending = resolver_cache.pop(_APR_PENDING_KEY, None) if isinstance(
        resolver_cache, dict) else None
    if not pending:
        return
    reproduced_guids = resolver_cache.setdefault(_APR_REPRODUCED_KEY, set())
    copy_set = _get_copy_set(ctx)
    for apr_guid, (src_apr, decided, members) in list(pending.items()):
        if apr_guid in reproduced_guids:
            continue
        by_guid = {_references._guid_str(m): m for _f, m in decided}
        missing = [(field_name, member_guid)
                   for field_name, member_guid in members
                   if member_guid not in by_guid
                   or member_guid not in copy_set]
        if missing:
            _wipe_stale_apr_dropped_records(dropped, apr_guid)
            for field_name, member_guid in missing:
                member = by_guid.get(member_guid)
                _append_owned_drop(dropped, DroppedItemRecord(
                    owner_kind="MoAlloAdhocProhib",
                    owner_guid=apr_guid,
                    owner_label="",
                    field_name=field_name,
                    item_name=(_references._item_label(member)
                               if member is not None else ""),
                    item_guid=member_guid,
                    reason="member not in copy set",
                ), ctx)
            continue
        _reproduce_one_apr(
            src_apr, apr_guid, decided, ctx, tag, copy_set, dropped,
            reproduced_guids)


# ----------------------------------------------------------------------------
# MoAffixAllomorph MsEnv/inflection-class/position fields: REPRODUCED (028).
# ----------------------------------------------------------------------------
#
# `InflectionClassesRC`, `MsEnvFeaturesOA`, `MsEnvPartOfSpeechRA`, `PositionRS`
# are REAL `MoAffixAllomorph`-only fields (data-model.md/fidelity_census.py).
# Cycle-16 first stopped the transfer being SILENT about them (one
# `DroppedItemRecord` per populated field); feature 028 then REPRODUCED all
# four (US1-US4). Each now has a real reproduce leg + Preview twin in this file
# (`_reproduce_msenv_pos_ra`, `_reproduce_inflection_classes_rc`,
# `_reproduce_msenv_features_oa`, `_reproduce_position_rs`), dispatched via
# `reproduce_moaffix_msenv_data` / `_plan_moaffix_msenv_decisions`. The
# never-silent guarantee survives as partial fidelity: an unresolvable
# value/POS/class/environment is REPORT_DROPPED by its own leg while the
# resolvable remainder is reproduced. The old field-level report-drop stub
# (`_report_dropped_moaffix_msenv_fields`) is retired (T016) -- no field routes
# to it any more. `_MOAFFIX_MSENV_FIELDS` remains the canonical field inventory
# (used by `_is_moaffix_allomorph` host-free detection and `_MSENV_ALL_FIELDS`).

_MOAFFIX_MSENV_FIELDS: tuple = (
    ("InflectionClassesRC", "collection"),
    ("MsEnvFeaturesOA", "atomic"),
    ("MsEnvPartOfSpeechRA", "atomic"),
    ("PositionRS", "collection"),
)


def _is_moaffix_allomorph(src_allo) -> bool:
    """True when `src_allo` is (or duck-types as) a `MoAffixAllomorph`.

    Real `ClassName` available -> match it exactly (disambiguates from
    `MoStemAllomorph`, which never carries these 4 fields at all). No
    `ClassName` available (host-free fakes) -> fall back to duck-typing:
    present if the fake exposes ANY of the 4 field names -- a
    `MoStemAllomorph` fixture that never sets them naturally reports
    nothing either way."""
    class_name = _owner_class_name(src_allo)
    if class_name is not None:
        return class_name == "MoAffixAllomorph"
    return any(hasattr(src_allo, field_name)
               for field_name, _ in _MOAFFIX_MSENV_FIELDS)


# ----------------------------------------------------------------------------
# Feature 028 -- affix-MsEnv reproduction dispatch seam (T005).
# ----------------------------------------------------------------------------
#
# `reproduce_allomorph_hung_data` (Move) and `plan_allomorph_hung_data_decisions`
# (Preview) dispatch the four MsEnv/inflection-class/position fields through a
# real reproduce leg + read-only Preview twin, mirroring the
# `_reproduce_phone_env_rc` / `_plan_phone_env_rc_decisions` pair.
#
# Rollout history (028 tasks.md): each field's reproduce leg landed one user
# story at a time (US1 MsEnvPartOfSpeechRA, US2 InflectionClassesRC,
# US3 MsEnvFeaturesOA, US4 PositionRS). During the rollout, any field not yet
# in `_MSENV_REPRODUCED_FIELDS` was report-dropped by a now-retired field-level
# stub so the never-silent guarantee held throughout. All four have landed
# (`_msenv_unreproduced_fields()` is now empty), so T016 retired that stub;
# each leg owns its own partial-fidelity report path.

# Field names (matching `_MOAFFIX_MSENV_FIELDS`) whose reproduce leg has landed
# -- now all four (US1 T007, US2 T009, US3 T011, US4 T013). Kept as the rollout
# invariant probe: `_msenv_unreproduced_fields()` MUST stay empty; if a future
# edit drops a field out of this set, that field silently loses fidelity, which
# the cycle-16 backstop test detects.
_MSENV_REPRODUCED_FIELDS: frozenset = frozenset(
    {"MsEnvPartOfSpeechRA", "InflectionClassesRC", "MsEnvFeaturesOA",
     "PositionRS"})

# Per-run dedup keys (SC-005/G4): source GUID -> resolved/created target item.
_MSENV_POS_RESOLVED_KEY = "__owned_msenv_pos_resolved__"
_MSENV_INFLCLASS_RESOLVED_KEY = "__owned_msenv_inflclass_resolved__"
# Issue #146: the Preview twins' run-wide "already planned for CREATE" sets --
# Move's dedup caches above turn a second reference into a reuse (LINK), so
# Preview must too. Only ever written into the Preview run's resolver cache.
_MSENV_POS_PLANNED_KEY = "__owned_msenv_pos_planned__"
_MSENV_INFLCLASS_PLANNED_KEY = "__owned_msenv_inflclass_planned__"


def _planned_set(resolver_cache, key) -> set:
    if not isinstance(resolver_cache, dict):
        return set()
    return resolver_cache.setdefault(key, set())


def _categories():
    """Lazy `categories` import -- same load-order posture every other
    `owned.py` -> `categories.py` call already documents."""
    if __package__:
        from . import categories as _c
    else:
        import categories as _c  # type: ignore
    return _c


def _cast_allomorph_for_hung_data(obj):
    """Concrete `IMoForm` subclass cast before `PhoneEnvRC` / `StemNameRA`
    reads (#322). Host-free fakes pass through via `categories._cast_to_concrete`."""
    if obj is None:
        return None
    return _categories()._cast_to_concrete(obj)


def _cast_moaffix_allomorph(obj):
    """`IMoAffixAllomorph(obj)` on a live host (the MCP-confirmed cast for
    `MsEnvPartOfSpeechRA`/`MsEnvFeaturesOA`/`PositionRS`), pass-through for
    host-free fakes."""
    try:
        from SIL.LCModel import IMoAffixAllomorph
        return IMoAffixAllomorph(obj)
    except Exception:
        return obj


def _cast_moaffix_form(obj):
    """`IMoAffixForm(obj)` on a live host (the MCP-confirmed cast for
    `InflectionClassesRC`, declared on the parent form), pass-through for
    host-free fakes."""
    try:
        from SIL.LCModel import IMoAffixForm
        return IMoAffixForm(obj)
    except Exception:
        return obj


# ---- US1 (T007) -- MsEnvPartOfSpeechRA -------------------------------------

def _resolve_or_create_msenv_pos(src_pos, ctx, tag, resolver_cache):
    """Resolve/create the target POS for an affix-MsEnv POS reference, dedup'd
    per run (G4/SC-005) via `resolver_cache`. Delegates to the single grammar
    POS path (`categories.resolve_or_create_target_pos`, R1). Returns the
    target POS, or `None` when it cannot be created."""
    pos_guid = _references._guid_str(src_pos)
    if not pos_guid:
        return None
    cache = resolver_cache.setdefault(_MSENV_POS_RESOLVED_KEY, {})
    if pos_guid in cache:
        return cache[pos_guid]
    ws_map = getattr(ctx, "_ws_map", None)
    target_pos = _categories().resolve_or_create_target_pos(
        ctx, src_pos, ws_map, tag)
    if target_pos is not None:
        cache[pos_guid] = target_pos
    return target_pos



_MSENV_POS_UNCREATABLE_REASON = "target POS not present and could not be created"


def _decide_msenv_pos_ra(src_allo, ctx, planned_guids=()):
    """The ONE MsEnvPartOfSpeechRA decision (#283):
    ``(src_pos, action, target_pos)`` -- LINK when the POS is already
    present (identity THEN natural key, T094 -- the same verdict
    `categories.resolve_or_create_target_pos` reaches) or planned for
    creation by an earlier allomorph this run (#146), CREATE when
    absent-but-creatable, REPORT_DROPPED when uncreatable. ``src_pos``
    is None when the source field is unset."""
    src_pos = getattr(_cast_moaffix_allomorph(src_allo),
                      "MsEnvPartOfSpeechRA", None)
    if src_pos is None:
        return None, None, None
    pos_guid = _references._guid_str(src_pos)
    target_pos = _resolve_target_pos_by_guid(
        getattr(ctx, "target_handle", None), pos_guid, src_pos=src_pos,
        source_handle=getattr(ctx, "source_handle", None))
    if target_pos is not None:
        return src_pos, ReferenceAction.LINK, target_pos
    if pos_guid and pos_guid in planned_guids:
        return src_pos, ReferenceAction.LINK, None
    if _categories().can_create_target_pos(
            getattr(ctx, "target_handle", None), src_pos,
            source_handle=getattr(ctx, "source_handle", None)):
        return src_pos, ReferenceAction.CREATE, None
    return src_pos, ReferenceAction.REPORT_DROPPED, None


def _reproduce_msenv_pos_ra(src_allo, new_allo, ctx, tag, resolver_cache,
                            dropped) -> None:
    """Move leg for `MsEnvPartOfSpeechRA` (US1, #283). Empty source ->
    no-op (FR-005/G2). Applies the ONE `_decide_msenv_pos_ra` decision
    (and Preview's planned record when present): a planned refusal is
    never reopened into a create, and a planned LINK whose POS vanished
    is a stale plan, not a silent create. Resolves/creates the target
    POS for LINK/CREATE; failure is REPORT_DROPPED (never-silent, G1)."""
    src_pos, action, _target = _decide_msenv_pos_ra(src_allo, ctx)
    if src_pos is None:
        return
    owner_guid = _references._guid_str(src_allo)
    owner_label = _references._item_label(src_allo)
    planned = _planned_hung_record(
        ctx, owner_guid, "MsEnvPartOfSpeechRA", _references._guid_str(src_pos))
    if planned is not None and planned.action == ReferenceAction.REPORT_DROPPED:
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            owner_label=owner_label, field_name="MsEnvPartOfSpeechRA",
            item_name=_references._item_label(src_pos),
            item_guid=_references._guid_str(src_pos),
            reason=planned.reason or _MSENV_POS_UNCREATABLE_REASON,
        ), ctx)
        return
    if (planned is not None and planned.action == ReferenceAction.LINK
            and action == ReferenceAction.CREATE):
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            owner_label=owner_label, field_name="MsEnvPartOfSpeechRA",
            item_name=_references._item_label(src_pos),
            item_guid=_references._guid_str(src_pos),
            reason=("planned LINK target absent at Move time; not created "
                    "(stale plan -- re-run Preview)"),
        ), ctx)
        return
    # Attempt the resolve/create unless a planned record forbids it
    # (above): the decision core's REPORT verdict is a Preview-parity
    # predicate, and the executor remains the authority on whether
    # creation actually works when no planned refusal binds it.
    target_pos = _resolve_or_create_msenv_pos(src_pos, ctx, tag, resolver_cache)
    if target_pos is not None:
        try:
            _verified_write.verified_setattr_or_raise(
                _cast_moaffix_allomorph(new_allo), "MsEnvPartOfSpeechRA",
                target_pos, log=_log)
        except Exception as exc:  # noqa: BLE001 -- reported, never silent
            _drop_failed_write(
                dropped, exc, src_pos, owner_kind="MoAffixAllomorph",
                owner_guid=owner_guid, owner_label=owner_label,
                field_name="MsEnvPartOfSpeechRA", ctx=ctx)
        return
    _append_owned_drop(dropped, DroppedItemRecord(
        owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
        owner_label=owner_label, field_name="MsEnvPartOfSpeechRA",
        item_name=_references._item_label(src_pos),
        item_guid=_references._guid_str(src_pos),
        reason=_MSENV_POS_UNCREATABLE_REASON,
    ), ctx)



def _plan_msenv_pos_ra(src_allo, ctx, dropped, resolver_cache=None) -> list:
    """Preview leg of MsEnvPartOfSpeechRA (#283): record the ONE
    `_decide_msenv_pos_ra` decision; Move applies this record."""
    planned = _planned_set(resolver_cache, _MSENV_POS_PLANNED_KEY)
    src_pos, action, target_pos = _decide_msenv_pos_ra(
        src_allo, ctx, planned_guids=planned)
    if src_pos is None:
        return []
    owner_guid = _references._guid_str(src_allo)
    pos_guid = _references._guid_str(src_pos)
    if action == ReferenceAction.CREATE:
        if pos_guid:
            planned.add(pos_guid)
        # Issue #172: Move creates this POS (and any absent ancestors) and
        # links its inflectable features; make Preview's link map say so.
        _categories().stash_feature_links_for_creatable_pos(ctx, src_pos)
    if action == ReferenceAction.REPORT_DROPPED:
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            owner_label=_references._item_label(src_allo),
            field_name="MsEnvPartOfSpeechRA",
            item_name=_references._item_label(src_pos),
            item_guid=pos_guid, reason=_MSENV_POS_UNCREATABLE_REASON,
        ), ctx)
        return [_hung_record("MoAffixAllomorph", owner_guid,
                             "MsEnvPartOfSpeechRA", action, src_pos,
                             reason=_MSENV_POS_UNCREATABLE_REASON)]
    return [_hung_record("MoAffixAllomorph", owner_guid,
                         "MsEnvPartOfSpeechRA", action, src_pos, target_pos)]


# ---- US2 (T009) -- InflectionClassesRC (read from the IMoAffixForm parent) --

_INFLCLASS_OUT_OF_CLOSURE_REASON = (
    "inflection class's owning POS not present in target (out of closure)"
)


def _resolve_or_create_infl_class(src_class, ctx, tag, resolver_cache):
    """Resolve/create the target inflection class for one InflectionClassesRC
    member, dedup'd per run (G4/SC-005). Delegates to the single grammar
    inflection-class path (`categories.resolve_or_create_inflection_class`,
    R5), closure-scoped. Returns the target class, or `None` when its owning
    POS is out-of-closure (caller reports)."""
    class_guid = _references._guid_str(src_class)
    if not class_guid:
        return None
    cache = resolver_cache.setdefault(_MSENV_INFLCLASS_RESOLVED_KEY, {})
    if class_guid in cache:
        return cache[class_guid]
    ws_map = getattr(ctx, "_ws_map", None)
    target_class = _categories().resolve_or_create_inflection_class(
        ctx, src_class, ws_map, tag)
    if target_class is not None:
        cache[class_guid] = target_class
    return target_class



def _decide_inflection_classes_rc(src_allo, ctx, planned_guids=()):
    """The ONE InflectionClassesRC decision (#283):
    ``[(src_class, action, target_class)]`` in source order -- LINK when
    present (or planned for creation by an earlier allomorph, #146),
    CREATE when absent-but-owning-POS-present, REPORT_DROPPED when the
    owning POS is out-of-closure. Read from the `IMoAffixForm` parent."""
    src_form = _cast_moaffix_form(src_allo)
    src_classes = list(getattr(src_form, "InflectionClassesRC", None) or [])
    cats = _categories()
    target = getattr(ctx, "target_handle", None)
    decisions = []
    for src_class in src_classes:
        class_guid = _references._guid_str(src_class)
        target_class = cats.resolve_target_inflection_class(target, class_guid)
        if target_class is not None:
            decisions.append((src_class, ReferenceAction.LINK, target_class))
        elif class_guid and class_guid in planned_guids:
            decisions.append((src_class, ReferenceAction.LINK, None))
        elif cats.can_create_inflection_class(
                target, src_class,
                source_handle=getattr(ctx, "source_handle", None)):
            decisions.append((src_class, ReferenceAction.CREATE, None))
        else:
            decisions.append(
                (src_class, ReferenceAction.REPORT_DROPPED, None))
    return decisions


def _reproduce_inflection_classes_rc(src_allo, new_allo, ctx, tag,
                                     resolver_cache, dropped) -> None:
    """Move leg for `InflectionClassesRC` (US2, #283). Empty source ->
    no-op (FR-005/G2). Applies the ONE `_decide_inflection_classes_rc`
    decision per class (and Preview's planned record when present): a
    planned refusal is never reopened into a create, a planned LINK
    whose class vanished is a stale plan. Resolvable classes are
    linked/created (dedup) and added; the rest REPORT_DROPPED
    (never-silent, G1), partial fidelity preserved."""
    decisions = _decide_inflection_classes_rc(src_allo, ctx)
    if not decisions:
        return
    owner_guid = _references._guid_str(src_allo)
    owner_label = _references._item_label(src_allo)
    new_coll = getattr(_cast_moaffix_form(new_allo), "InflectionClassesRC", None)
    for src_class, action, _target in decisions:
        class_guid = _references._guid_str(src_class)
        planned = _planned_hung_record(
            ctx, owner_guid, "InflectionClassesRC", class_guid)
        if planned is not None and planned.action == ReferenceAction.REPORT_DROPPED:
            _append_owned_drop(dropped, DroppedItemRecord(
                owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
                owner_label=owner_label, field_name="InflectionClassesRC",
                item_name=_references._item_label(src_class),
                item_guid=class_guid,
                reason=planned.reason or _INFLCLASS_OUT_OF_CLOSURE_REASON,
            ), ctx)
            continue
        if (planned is not None and planned.action == ReferenceAction.LINK
                and action == ReferenceAction.CREATE):
            _append_owned_drop(dropped, DroppedItemRecord(
                owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
                owner_label=owner_label, field_name="InflectionClassesRC",
                item_name=_references._item_label(src_class),
                item_guid=class_guid,
                reason=("planned LINK target absent at Move time; not "
                        "created (stale plan -- re-run Preview)"),
            ), ctx)
            continue
        # As MsEnvPartOfSpeechRA: attempt unless a planned record
        # forbids it; the executor is the authority absent a plan.
        target_class = _resolve_or_create_infl_class(
            src_class, ctx, tag, resolver_cache)
        if target_class is not None:
            _link_resolved_item(
                dropped, new_coll, target_class, src_class,
                owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
                owner_label=owner_label, field_name="InflectionClassesRC",
                ctx=ctx)
            continue
        _append_owned_drop(dropped, DroppedItemRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            owner_label=owner_label, field_name="InflectionClassesRC",
            item_name=_references._item_label(src_class),
            item_guid=class_guid, reason=_INFLCLASS_OUT_OF_CLOSURE_REASON,
        ), ctx)



def _plan_inflection_classes_rc(src_allo, ctx, dropped, resolver_cache=None) -> list:
    """Preview leg of InflectionClassesRC (#283): record the ONE
    `_decide_inflection_classes_rc` decision per class; Move applies
    these records."""
    planned = _planned_set(resolver_cache, _MSENV_INFLCLASS_PLANNED_KEY)
    decisions = _decide_inflection_classes_rc(
        src_allo, ctx, planned_guids=planned)
    owner_guid = _references._guid_str(src_allo)
    owner_label = _references._item_label(src_allo)
    records = []
    for src_class, action, target_class in decisions:
        class_guid = _references._guid_str(src_class)
        if action == ReferenceAction.CREATE and class_guid:
            planned.add(class_guid)
        if action == ReferenceAction.REPORT_DROPPED:
            _report_owned_plan_drop(dropped, DroppedItemRecord(
                owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
                owner_label=owner_label, field_name="InflectionClassesRC",
                item_name=_references._item_label(src_class),
                item_guid=class_guid,
                reason=_INFLCLASS_OUT_OF_CLOSURE_REASON,
            ), ctx)
            records.append(_hung_record(
                "MoAffixAllomorph", owner_guid, "InflectionClassesRC",
                action, src_class, reason=_INFLCLASS_OUT_OF_CLOSURE_REASON))
            continue
        records.append(_hung_record(
            "MoAffixAllomorph", owner_guid, "InflectionClassesRC",
            action, src_class, target_class))
    return records


# ---- US3 (T011) -- MsEnvFeaturesOA (owned atomic IFsFeatStruc) -------------

_MSENV_FEATSTRUC_UNRESOLVABLE_REASON = (
    "MsEnv feature value not present in target feature system: "
    "resolve-only, never created"
)
_MSENV_FEATSTRUC_UNCREATABLE_REASON = (
    "target feature-structure factory not obtainable -- MsEnvFeaturesOA could "
    "not be reproduced"
)
_MSENV_FEATSTRUC_WRITE_FAILED_REASON = (
    "target feature structure could not be created or assigned -- "
    "MsEnvFeaturesOA could not be reproduced"
)
_MSENV_FEATSPEC_WRITE_FAILED_REASON = (
    "MsEnv feature value resolved in target, but its feature specification "
    "could not be created, wired or added to the new structure"
)
_MSENV_FEATSTRUC_UNREADABLE_REASON = (
    "MsEnvFeaturesOA feature structure present but its feature specs could not "
    "be enumerated -- reported rather than silently dropped"
)


def _cast_ifs_closed_value(spec):
    """`IFsClosedValue(spec)` on a live host (the concrete feature-spec subtype
    carrying `FeatureRA`/`ValueRA`), pass-through for host-free fakes."""
    try:
        from SIL.LCModel import IFsClosedValue
        return IFsClosedValue(spec)
    except Exception:
        return spec


def _cast_ifs_closed_feature(feat):
    """`IFsClosedFeature(feat)` on a live host. `FeaturesOC` yields
    `IFsFeatDefn`-typed items on which `ValuesOC` is invisible to pythonnet
    (#317); pass-through for host-free fakes and for non-closed features
    (the cast raises, so complex/open features keep reading as no `ValuesOC`)."""
    try:
        from SIL.LCModel import IFsClosedFeature
        return IFsClosedFeature(feat)
    except Exception:
        return feat


def _msenv_spec_key(spec):
    """Comparable identity of one feature spec: `(feature_guid, value)`, where
    `value` is the value GUID for a closed spec and the frozenset of nested keys
    for a complex one -- so a half-copied nested structure is not mistaken for
    a complete copy."""
    if _owner_class_name(spec) == "FsComplexValue":
        cx = _cast_ifs_complex_value(spec)
        value = frozenset(_msenv_spec_key(sp) for sp in _nested_specs(cx))
        return _references._guid_str(getattr(cx, "FeatureRA", None)), value
    cv = _cast_ifs_closed_value(spec)
    return (_references._guid_str(getattr(cv, "FeatureRA", None)),
            _references._guid_str(getattr(cv, "ValueRA", None)))


def _cast_ifs_complex_value(spec):
    """`IFsComplexValue(spec)` on a live host, pass-through for fakes."""
    try:
        from SIL.LCModel import IFsComplexValue
        return IFsComplexValue(spec)
    except Exception:
        return spec


def _cast_ifs_feat_struc(struct):
    """`IFsFeatStruc(struct)` on a live host, pass-through for fakes."""
    try:
        from SIL.LCModel import IFsFeatStruc
        return IFsFeatStruc(struct)
    except Exception:
        return struct


def _nested_specs(complex_value) -> list:
    """Specs of the structure a complex value owns. `ValueOA` comes back
    base-typed, hiding `FeatureSpecsOC` until cast."""
    nested = getattr(complex_value, "ValueOA", None)
    if nested is None:
        return []
    return list(_cast_ifs_feat_struc(nested).FeatureSpecsOC)


def _resolve_msenv_type(target, src_type):
    """Target `IFsFeatStrucType` for `src_type` by GUID from
    `MsFeatureSystemOA.TypesOC`, or None. Issue #139: the owned create
    leg wires TypeRA itself now, so flexicon's create-path write (the
    leg that used to carry it) can be deleted."""
    type_guid = _references._guid_str(src_type)
    if not type_guid:
        return None
    try:
        types = target.Cache.LangProject.MsFeatureSystemOA.TypesOC
    except (AttributeError, TypeError):
        return None
    for tgt_type in types or []:
        if _references._guid_str(tgt_type) == type_guid:
            return tgt_type
    return None


def _report_lost_msenv_type(new_fs, src_fs, dropped, owner_guid, owner_label,
                            ctx=None) -> None:
    """Report a structure type that did not arrive (unresolvable in the
    target, or no structure landed to carry it)."""
    src_type = getattr(src_fs, "TypeRA", None)
    if src_type is None:
        return
    if new_fs is not None and _references._guid_str(
            getattr(new_fs, "TypeRA", None)) == _references._guid_str(src_type):
        return
    _append_msenv_drop(dropped, DroppedItemRecord(
        owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
        owner_label=owner_label, field_name="MsEnvFeaturesOA",
        item_name=_references._item_label(src_type),
        item_guid=_references._guid_str(src_type),
        reason="feature structure copied without its type"), ctx)


def _wire_msenv_type(new_fs, src_fs, target, dropped, owner_guid,
                     owner_label, ctx=None) -> None:
    """Issue #139: set `new_fs.TypeRA` from the source structure's type,
    resolved by GUID in the target. Already-correct is a no-op; an
    unresolvable or unwritable type is REPORT_DROPPED exactly once
    (never silent, never duplicated by a second writer)."""
    src_type = getattr(src_fs, "TypeRA", None)
    if src_type is None or new_fs is None:
        return
    if _references._guid_str(getattr(new_fs, "TypeRA", None)) == \
            _references._guid_str(src_type):
        return
    tgt_type = _resolve_msenv_type(target, src_type)
    if tgt_type is None:
        _report_lost_msenv_type(new_fs, src_fs, dropped, owner_guid,
                                owner_label, ctx=ctx)
        return
    ok, detail = _verified_write.verified_setattr(
        _cast_ifs_feat_struc(new_fs), "TypeRA", tgt_type,
        catch=(Exception,), log=_log)
    if not ok:
        _log.warning(
            "owned._wire_msenv_type: TypeRA write failed for allomorph %s: %s",
            owner_guid, detail)
        _report_lost_msenv_type(new_fs, src_fs, dropped, owner_guid,
                                owner_label, ctx=ctx)


def _existing_msenv_struct(new_allo):
    """`(structure, spec_keys)` already on `new_allo.MsEnvFeaturesOA`, or
    `(None, empty set)`. flexicon's `Allomorphs.ApplySyncableProperties` writes
    the structure first, preserving its GUID; when one of its values does not
    resolve it raises part-way and leaves the structure incomplete (#317)."""
    try:
        fs = getattr(_cast_moaffix_allomorph(new_allo), "MsEnvFeaturesOA", None)
        if fs is None:
            return None, frozenset()
        return fs, frozenset(_msenv_spec_key(sp) for sp in fs.FeatureSpecsOC)
    except Exception:  # noqa: BLE001 -- unreadable -> the leg writes its own
        return None, frozenset()


def _complex_spec_resolves(target, spec) -> bool:
    """True when complex `spec`'s feature and everything nested under it exist
    in the target. Retained as the all-or-nothing predicate; the partition
    below is partial-fidelity (a resolvable complex spec is carried and each
    unresolvable nested endpoint reported once)."""
    if _owner_class_name(spec) != "FsComplexValue":
        return False
    cx = _cast_ifs_complex_value(spec)
    feat_guid = _references._guid_str(getattr(cx, "FeatureRA", None))
    try:
        features = target.Cache.LangProject.MsFeatureSystemOA.FeaturesOC
        if not feat_guid or all(
                _references._guid_str(f) != feat_guid for f in features):
            return False
        nested = _nested_specs(cx)
    except (AttributeError, TypeError):
        return False
    for sp in nested:
        if _owner_class_name(sp) == "FsComplexValue":
            if not _complex_spec_resolves(target, sp):
                return False
            continue
        cv = _cast_ifs_closed_value(sp)
        if _resolve_msenv_closed_value(
                target, getattr(cv, "FeatureRA", None),
                getattr(cv, "ValueRA", None))[1] is None:
            return False
    return True


def _resolve_msenv_closed_value(target, src_feat, src_val):
    """Resolve one MsEnv feature-value spec against the target feature system
    BY GUID, reusing feature 031's closed-feature machinery
    (`Cache.LangProject.MsFeatureSystemOA.FeaturesOC` -> `IFsClosedFeature`
    with `.ValuesOC` of `IFsSymFeatVal`; the same iteration idiom as
    `categories.exception_features_execute_action`).

    Returns `(target_feature, target_value)` when both resolve, else
    `(None, None)`. A feature present but lacking `.ValuesOC` (complex/open,
    non-closed) or a value GUID absent under the matched feature both yield
    `(None, None)` -- the caller reports these (out of scope, never created)."""
    feat_guid = _references._guid_str(src_feat)
    val_guid = _references._guid_str(src_val)
    if not feat_guid or not val_guid:
        return None, None
    try:
        feature_system = target.Cache.LangProject.MsFeatureSystemOA
    except (AttributeError, TypeError):
        return None, None
    for feat in getattr(feature_system, "FeaturesOC", None) or []:
        if _references._guid_str(feat) != feat_guid:
            continue
        values = getattr(_cast_ifs_closed_feature(feat), "ValuesOC", None)
        if values is None:  # complex/open feature -- out of scope (report)
            return None, None
        for val in values:
            if _references._guid_str(val) == val_guid:
                return feat, val
        return None, None  # matched feature but value absent
    return None, None


def _read_msenv_feature_specs(src_fs):
    """Read a source `IFsFeatStruc`'s `FeatureSpecsOC` as a list. Returns
    `None` when the collection cannot be enumerated at all (a populated but
    unreadable structure -- the caller reports it, never-silent), an empty
    list for a genuinely empty structure (the caller no-ops -- never create an
    empty structure), else the list of specs."""
    specs = getattr(src_fs, "FeatureSpecsOC", None)
    if specs is None:
        return None
    try:
        return list(specs)
    except TypeError:
        return None


def _resolve_msenv_feature(target, src_feat):
    """Target feature for `src_feat` by GUID from
    `MsFeatureSystemOA.FeaturesOC`, or None (issue #139 complex specs)."""
    feat_guid = _references._guid_str(src_feat)
    if not feat_guid:
        return None
    try:
        features = target.Cache.LangProject.MsFeatureSystemOA.FeaturesOC
    except (AttributeError, TypeError):
        return None
    for feat in features or []:
        if _references._guid_str(feat) == feat_guid:
            return feat
    return None


#: Nesting cap for complex MsEnv specs, matching the tail writer's
#: `_FEAT_STRUC_MAX_DEPTH` so both legs refuse the same structures.
_MSENV_MAX_DEPTH = 8


def _partition_msenv_specs(specs, target, _depth=0):
    """Partition feature-value `specs` against `target`'s feature system.

    Returns `(resolved, resolved_complex, unresolved)`:
    `resolved` is `[(src_spec, target_feat, target_val), ...]` (closed);
    `resolved_complex` is `[(src_spec, target_feat, nested_partition), ...]`
    where `nested_partition` is this function's triple for the nested
    structure (issue #139: the owned create leg carries complex specs
    itself, recursively, so flexicon's create-path leg can go);
    `unresolved` is `[(src_spec, src_feat, src_val), ...]` (issue #283:
    the spec rides along so its planned record keys by spec GUID),
    one entry per lost
    endpoint -- a complex spec whose feature does not resolve reports
    once (its nested endpoints are not separately reported: no
    duplicate), while a carried complex spec's unresolvable nested
    endpoints each report once (no lost report). Partial fidelity
    throughout, matching the closed-spec posture."""
    resolved: list = []
    resolved_complex: list = []
    unresolved: list = []
    for spec in specs:
        if _owner_class_name(spec) == "FsComplexValue":
            cx = _cast_ifs_complex_value(spec)
            src_feat = getattr(cx, "FeatureRA", None)
            target_feat = _resolve_msenv_feature(target, src_feat)
            if target_feat is None or _depth >= _MSENV_MAX_DEPTH:
                unresolved.append((spec, src_feat, None))
                continue
            nested = _partition_msenv_specs(
                _nested_specs(cx), target, _depth + 1)
            resolved_complex.append((spec, target_feat, nested))
            unresolved.extend(nested[2])
            continue
        cv = _cast_ifs_closed_value(spec)
        src_feat = getattr(cv, "FeatureRA", None)
        src_val = getattr(cv, "ValueRA", None)
        if src_val is None:  # complex/open spec (no closed value) -- report
            unresolved.append((spec, src_feat, src_val))
            continue
        target_feat, target_val = _resolve_msenv_closed_value(
            target, src_feat, src_val)
        if target_feat is not None and target_val is not None:
            resolved.append((spec, target_feat, target_val))
        else:
            unresolved.append((spec, src_feat, src_val))
    return resolved, resolved_complex, unresolved


def _msenv_feature_factories(target, need_complex=False):
    """`(structure_factory, closed_value_factory, complex_value_factory)`,
    or `None` when a needed factory is unobtainable. The complex factory
    (issue #139) is only requested when complex specs will be written,
    so a host/fake without it does not break the closed-only leg.
    Shared by Move and Preview so both make the same check (#307).
    `_get_owned_factory` RAISES on a failed lookup, so a raise counts
    as unobtainable just as a `None` does. Read-only: never calls
    `Create`."""
    try:
        factories = [_get_owned_factory(target, "IFsFeatStrucFactory"),
                     _get_owned_factory(target, "IFsClosedValueFactory"),
                     _get_owned_factory(target, "IFsComplexValueFactory")
                     if need_complex else None]
    except Exception:  # noqa: BLE001 -- caller reports the field drop
        return None
    needed = factories if need_complex else factories[:2]
    return None if any(f is None for f in needed) else tuple(factories)


def _decide_msenv_features_oa(src_allo, ctx):
    """The ONE MsEnvFeaturesOA decision (#283), shared by both twins.

    Returns a dict: `state` absent|empty|unreadable|present, `src_fs`,
    `specs`, `resolved` / `resolved_complex` / `unresolved` (the
    `_partition_msenv_specs` triple, unresolved entries carrying their
    spec), `factories_ok`. Preview records one decision per spec keyed
    by SPEC guid (the identity Move needs -- previously records were
    keyed by target value GUID, which Move could not match back to the
    spec it was about to write); Move applies those records and only
    re-partitions the specs not already present on the target structure.
    """
    src_fs = getattr(_cast_moaffix_allomorph(src_allo), "MsEnvFeaturesOA", None)
    decision = {"state": "absent", "src_fs": src_fs, "specs": [],
                "resolved": [], "resolved_complex": [], "unresolved": [],
                "factories_ok": True}
    if src_fs is None:
        return decision
    specs = _read_msenv_feature_specs(src_fs)
    if specs is None:
        decision["state"] = "unreadable"
        return decision
    if not specs:
        decision["state"] = "empty"
        return decision
    target = getattr(ctx, "target_handle", None)
    resolved, resolved_complex, unresolved = _partition_msenv_specs(
        specs, target)
    decision.update(
        state="present", specs=specs, resolved=resolved,
        resolved_complex=resolved_complex, unresolved=unresolved,
        factories_ok=_msenv_feature_factories(
            target, need_complex=bool(resolved_complex)) is not None)
    return decision

def _drop_msenv_spec(dropped, owner_guid, owner_label, src_feat, src_val,
                     reason=_MSENV_FEATSTRUC_UNRESOLVABLE_REASON, ctx=None):
    """REPORT_DROPPED for one MsEnv feature-value spec that is unresolvable/
    complex, or (per `reason`) failed to write (never-silent, G1). Item identity
    is the value when present, else the feature (a complex/open spec has no
    value)."""
    item = src_val if src_val is not None else src_feat
    _append_msenv_drop(dropped, DroppedItemRecord(
        owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
        owner_label=owner_label, field_name="MsEnvFeaturesOA",
        item_name=_references._item_label(item),
        item_guid=_references._guid_str(item),
        reason=reason,
    ), ctx)


def _drop_msenv_field(dropped, owner_guid, owner_label, src_fs, reason,
                      ctx=None) -> None:
    """Field-level REPORT_DROPPED for the whole `MsEnvFeaturesOA` (identity =
    the source structure) -- used when the structure is present but cannot be
    reproduced as a unit (specs unreadable, factory unobtainable, or the
    create/assign failed). Keeps the never-silent guarantee (G1) and the cycle-16 rollout backstop."""
    _append_msenv_drop(dropped, DroppedItemRecord(
        owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
        owner_label=owner_label, field_name="MsEnvFeaturesOA",
        item_name=_references._item_label(src_fs),
        item_guid=_references._guid_str(src_fs),
        reason=reason,
    ), ctx)


def _write_msenv_specs(new_fs, partition, factories, target, dropped,
                       owner_guid, owner_label, ctx=None) -> bool:
    """Write one partition triple onto `new_fs` (issue #139 recursive
    writer). Closed specs are created GUID-preserved and verified-added;
    complex specs create/reuse an `IFsComplexValue` plus its owned
    nested structure (completed in place when a half-copied one is
    already present -- never a duplicate), recurse, and wire the nested
    TypeRA. Returns True when at least one spec landed on `new_fs`.
    Every failed spec is REPORT_DROPPED once."""
    resolved, resolved_complex, _unresolved = partition
    fs_factory, cv_factory, cx_factory = factories
    landed = False
    for src_spec, target_feat, target_val in resolved:
        new_cv = _create_owned_via_factory(
            cv_factory, _references._guid_str(src_spec))
        try:
            if new_cv is None:
                raise ValueError("closed-value factory created nothing")
            _verified_write.verified_setattr_or_raise(
                new_cv, "FeatureRA", target_feat, log=_log)
            _verified_write.verified_setattr_or_raise(
                new_cv, "ValueRA", target_val, log=_log)
            specs_coll = new_fs.FeatureSpecsOC
        except Exception as exc:  # noqa: BLE001 -- reported, never silent
            _log.warning(
                "owned._write_msenv_specs: feature spec write failed "
                "for allomorph %s: %s", owner_guid, exc, exc_info=True)
            _drop_msenv_spec(dropped, owner_guid, owner_label,
                             target_feat, target_val,
                             _MSENV_FEATSPEC_WRITE_FAILED_REASON, ctx=ctx)
            continue
        # R6 verified write (#869): only a read-back-confirmed spec counts
        # as landed; a silent Add no-op drops like a raised write.
        ok, detail = _verified_write.verified_add(
            specs_coll, new_cv, item_guid=_references._guid_str(new_cv),
            label="FeatureSpecsOC", catch=(Exception,), log=_log)
        if ok:
            landed = True
            continue
        if "returned normally" in detail:
            detail = ("FeatureSpecsOC.Add returned normally but closed "
                      "value absent on read-back")
        _log.warning(
            "owned._write_msenv_specs: feature spec Add failed "
            "for allomorph %s: %s", owner_guid, detail)
        _drop_msenv_spec(
            dropped, owner_guid, owner_label, target_feat, target_val,
            f"{_MSENV_FEATSPEC_WRITE_FAILED_REASON} ({detail})", ctx=ctx)
    for src_spec, target_feat, nested_partition in resolved_complex:
        cx = _cast_ifs_complex_value(src_spec)
        src_nested_fs = getattr(cx, "ValueOA", None)
        # Complete a half-copied complex spec in place (#317): an
        # existing FsComplexValue for the same feature is reused, its
        # nested structure filled with only the specs it lacks.
        existing_cx = None
        for sp in list(getattr(new_fs, "FeatureSpecsOC", None) or []):
            if _owner_class_name(sp) != "FsComplexValue":
                continue
            if _references._guid_str(getattr(
                    _cast_ifs_complex_value(sp), "FeatureRA", None)) == \
                    _references._guid_str(target_feat):
                existing_cx = _cast_ifs_complex_value(sp)
                break
        if existing_cx is not None:
            nested_fs = getattr(existing_cx, "ValueOA", None)
            if nested_fs is None:
                nested_fs = _create_owned_via_factory(
                    fs_factory, _references._guid_str(src_nested_fs))
                try:
                    if nested_fs is None:
                        raise ValueError(
                            "feature-structure factory created nothing")
                    _verified_write.verified_setattr_or_raise(
                        existing_cx, "ValueOA", nested_fs, log=_log)
                except Exception as exc:  # noqa: BLE001 -- reported
                    _log.warning(
                        "owned._write_msenv_specs: nested structure "
                        "assign failed for allomorph %s: %s",
                        owner_guid, exc, exc_info=True)
                    _drop_msenv_spec(
                        dropped, owner_guid, owner_label, target_feat, None,
                        _MSENV_FEATSPEC_WRITE_FAILED_REASON, ctx=ctx)
                    continue
            nested_fs = _cast_ifs_feat_struc(nested_fs)
            have_nested = {_msenv_spec_key(sp) for sp in
                           getattr(nested_fs, "FeatureSpecsOC", None) or []}
            nested_partition = (
                [r for r in nested_partition[0]
                 if _msenv_spec_key(r[0]) not in have_nested],
                [r for r in nested_partition[1]
                 if _msenv_spec_key(r[0]) not in have_nested],
                nested_partition[2])
            if _write_msenv_specs(nested_fs, nested_partition, factories,
                                  target, dropped, owner_guid,
                                  owner_label, ctx=ctx):
                landed = True
            elif have_nested:
                landed = True  # already carried (partially) before us
            if src_nested_fs is not None:
                _wire_msenv_type(nested_fs, src_nested_fs, target, dropped,
                                 owner_guid, owner_label, ctx=ctx)
            continue
        new_cx = _create_owned_via_factory(
            cx_factory, _references._guid_str(src_spec))
        nested_fs = _create_owned_via_factory(
            fs_factory, _references._guid_str(src_nested_fs))
        try:
            if new_cx is None or nested_fs is None:
                raise ValueError("complex-value/structure factory "
                                 "created nothing")
            new_cx = _cast_ifs_complex_value(new_cx)
            _verified_write.verified_setattr_or_raise(
                new_cx, "FeatureRA", target_feat, log=_log)
            _verified_write.verified_setattr_or_raise(
                new_cx, "ValueOA", nested_fs, log=_log)
            specs_coll = new_fs.FeatureSpecsOC
        except Exception as exc:  # noqa: BLE001 -- reported, never silent
            _log.warning(
                "owned._write_msenv_specs: complex spec write failed "
                "for allomorph %s: %s", owner_guid, exc, exc_info=True)
            _drop_msenv_spec(dropped, owner_guid, owner_label,
                             target_feat, None,
                             _MSENV_FEATSPEC_WRITE_FAILED_REASON, ctx=ctx)
            continue
        ok, detail = _verified_write.verified_add(
            specs_coll, new_cx, item_guid=_references._guid_str(new_cx),
            label="FeatureSpecsOC", catch=(Exception,), log=_log)
        if not ok:
            _log.warning(
                "owned._write_msenv_specs: complex spec Add failed "
                "for allomorph %s: %s", owner_guid, detail)
            _drop_msenv_spec(
                dropped, owner_guid, owner_label, target_feat, None,
                f"{_MSENV_FEATSPEC_WRITE_FAILED_REASON} ({detail})", ctx=ctx)
            continue
        landed = True
        nested_fs = _cast_ifs_feat_struc(nested_fs)
        _write_msenv_specs(nested_fs, nested_partition, factories, target,
                           dropped, owner_guid, owner_label, ctx=ctx)
        if src_nested_fs is not None:
            _wire_msenv_type(nested_fs, src_nested_fs, target, dropped,
                             owner_guid, owner_label, ctx=ctx)
    return landed


def _reproduce_msenv_features_oa(src_allo, new_allo, ctx, tag, resolver_cache,
                                 dropped) -> None:
    """Move leg for `MsEnvFeaturesOA` (US3, R3; sole create-path writer
    since issue #139). Empty/absent source -> no-op: never create an
    empty structure, never blank a populated target field (FR-005/G2).

    Present -> deep-copy the owned `IFsFeatStruc`, including complex
    specs (recursively) and the structure TypeRA. Each spec resolves
    BY GUID; this leg links, never creates a feature. Unresolvable
    endpoints REPORT_DROPPED once, resolvable remainder still lands.
    Issue #283: Preview's planned records (keyed by spec GUID) bind
    Move -- a planned refusal is never reopened by a value that has
    since appeared, a planned LINK whose endpoint vanished is a stale
    plan. Never raises: failed create/assign caught and REPORTED."""
    decision = _decide_msenv_features_oa(src_allo, ctx)
    if decision["state"] in ("absent", "empty"):
        return
    src_fs = decision["src_fs"]
    owner_guid = _references._guid_str(src_allo)
    owner_label = _references._item_label(src_allo)
    target = ctx.target_handle
    field_planned = _planned_hung_record(
        ctx, owner_guid, "MsEnvFeaturesOA", _references._guid_str(src_fs))
    if decision["state"] == "unreadable":
        reason = _MSENV_FEATSTRUC_UNREADABLE_REASON
        if (field_planned is not None
                and field_planned.action == ReferenceAction.REPORT_DROPPED
                and field_planned.reason):
            reason = field_planned.reason
        _drop_msenv_field(dropped, owner_guid, owner_label, src_fs,
                          reason, ctx=ctx)
        return
    # A structure already present (re-run / partial copy) is completed
    # in place, never replaced (#317).
    new_fs, have = _existing_msenv_struct(new_allo)
    missing = [sp for sp in decision["specs"]
               if _msenv_spec_key(sp) not in have]
    if not missing:
        _wire_msenv_type(new_fs, src_fs, target, dropped, owner_guid,
                         owner_label, ctx=ctx)
        return
    if (field_planned is not None
            and field_planned.action == ReferenceAction.REPORT_DROPPED):
        if new_fs is not None and not have:
            _clear_msenv_struct(new_allo)
        _drop_msenv_field(
            dropped, owner_guid, owner_label, src_fs,
            field_planned.reason or _MSENV_FEATSTRUC_UNCREATABLE_REASON,
            ctx=ctx)
        return
    resolved, resolved_complex, unresolved = _partition_msenv_specs(
        missing, target)
    for spec, src_feat, src_val in unresolved:
        planned = _planned_hung_record(
            ctx, owner_guid, "MsEnvFeaturesOA", _references._guid_str(spec))
        if planned is not None and planned.action == ReferenceAction.REPORT_DROPPED:
            reason = planned.reason or _MSENV_FEATSTRUC_UNRESOLVABLE_REASON
        elif planned is not None and planned.action == ReferenceAction.LINK:
            reason = ("planned LINK target absent at Move time; not "
                      "created (stale plan -- re-run Preview)")
        else:
            reason = _MSENV_FEATSTRUC_UNRESOLVABLE_REASON
        _drop_msenv_spec(dropped, owner_guid, owner_label, src_feat, src_val,
                         reason=reason, ctx=ctx)
    # A spec Preview refused that resolves now stays refused.
    def _kept(entries, label_of):
        kept = []
        for entry in entries:
            planned = _planned_hung_record(
                ctx, owner_guid, "MsEnvFeaturesOA",
                _references._guid_str(entry[0]))
            if (planned is not None
                    and planned.action == ReferenceAction.REPORT_DROPPED):
                _drop_msenv_spec(
                    dropped, owner_guid, owner_label, *label_of(entry),
                    reason=(planned.reason
                            or _MSENV_FEATSTRUC_UNRESOLVABLE_REASON),
                    ctx=ctx)
                continue
            kept.append(entry)
        return kept

    resolved = _kept(resolved, lambda e: (e[1], e[2]))
    resolved_complex = _kept(resolved_complex, lambda e: (e[1], None))
    partition = (resolved, resolved_complex, unresolved)
    if not resolved and not resolved_complex:
        if new_fs is not None and not have:
            _clear_msenv_struct(new_allo)
            new_fs = None
        if not have:
            _report_lost_msenv_type(new_fs, src_fs, dropped, owner_guid,
                                    owner_label, ctx=ctx)
        return
    factories = _msenv_feature_factories(
        target, need_complex=bool(resolved_complex))
    if factories is None:
        if new_fs is not None and not have:
            _clear_msenv_struct(new_allo)
        _drop_msenv_field(dropped, owner_guid, owner_label, src_fs,
                          _MSENV_FEATSTRUC_UNCREATABLE_REASON, ctx=ctx)
        return
    fs_factory = factories[0]
    if new_fs is None:
        new_fs = _create_owned_via_factory(fs_factory, _references._guid_str(src_fs))
        try:
            if new_fs is None:
                raise ValueError("feature-structure factory created nothing")
            _verified_write.verified_setattr_or_raise(
                _cast_moaffix_allomorph(new_allo), "MsEnvFeaturesOA",
                new_fs, log=_log)
        except Exception as exc:  # noqa: BLE001 -- reported, never silent
            _log.warning(
                "owned._reproduce_msenv_features_oa: structure create/assign failed "
                "for allomorph %s: %s", owner_guid, exc, exc_info=True)
            _drop_msenv_field(dropped, owner_guid, owner_label, src_fs,
                              _MSENV_FEATSTRUC_WRITE_FAILED_REASON, ctx=ctx)
            return
    landed = _write_msenv_specs(new_fs, partition, factories, target,
                                dropped, owner_guid, owner_label, ctx=ctx)
    if not landed and not have:
        _clear_msenv_struct(new_allo)
        _report_lost_msenv_type(None, src_fs, dropped, owner_guid,
                                owner_label, ctx=ctx)
        return
    _wire_msenv_type(new_fs, src_fs, target, dropped, owner_guid,
                     owner_label, ctx=ctx)

def _clear_msenv_struct(new_allo) -> None:
    """Never leave an empty structure behind (INV-2). Best-effort: the caller
    has already reported the loss."""
    try:
        _verified_write.verified_setattr_or_raise(
            _cast_moaffix_allomorph(new_allo), "MsEnvFeaturesOA", None,
            log=_log)
    except Exception:  # noqa: BLE001
        _log.debug("owned._clear_msenv_struct: clear failed", exc_info=True)


def _create_owned_via_factory(factory, guid_str, kind="owned child"):
    """Create an owned child via a `.Create(guid)` factory, preserving the
    source GUID for re-run determinism, falling back to the no-arg `.Create()`
    overload host-free / when the guid overload is unavailable. `None` on any
    failure (caller degrades, never crashes).

    This is the canonical GUID-preserving creation helper for the engine: a
    transferred object MUST keep its source GUID, so that a target object
    holding that GUID is recognisably the same object on a later run. Any
    fallback to a minted identity is LOGGED (feature 033) -- unjustified GUID
    loss is a defect, and a logged reason is what makes a given loss justified.
    """
    guid_arg = _guid_for_create(guid_str) if guid_str else None
    if guid_arg is not None:
        try:
            return factory.Create(guid_arg)
        except Exception as exc:  # noqa: BLE001 -- overload absent / GUID taken
            _log_guid_fallback(kind, guid_str, exc)
    try:
        return factory.Create()
    except Exception:
        return None


def _log_guid_fallback(kind, guid, exc):
    """Record WHY a source GUID could not be preserved (feature 033)."""
    import logging as _logging
    _logging.getLogger("gramtrans.Lib.owned").warning(
        "%s: Create(Guid=%s) failed (%s: %s); falling back to a NEW identity. "
        "The source GUID could not be preserved for this object.",
        kind, guid, type(exc).__name__, exc)


def _plan_msenv_features_oa(src_allo, ctx, dropped) -> list:
    """Preview leg of MsEnvFeaturesOA (#283): record the ONE
    `_decide_msenv_features_oa` decision -- one record per spec keyed by
    SPEC guid (LINK for resolved closed/complex, REPORT_DROPPED with
    reason for unresolved endpoints, nested included), a field-level
    REPORT_DROPPED record for unreadable specs / unobtainable factory,
    plus TypeRA loss parity with Move (#139). Move applies these
    records; refusals never reopen. Writes nothing."""
    decision = _decide_msenv_features_oa(src_allo, ctx)
    if decision["state"] in ("absent", "empty"):
        return []
    owner_guid = _references._guid_str(src_allo)
    owner_label = _references._item_label(src_allo)
    src_fs = decision["src_fs"]
    if decision["state"] == "unreadable":
        _drop_msenv_field(dropped, owner_guid, owner_label, src_fs,
                          _MSENV_FEATSTRUC_UNREADABLE_REASON, ctx=ctx)
        return [ReferenceDecisionRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            field_name="MsEnvFeaturesOA",
            action=ReferenceAction.REPORT_DROPPED,
            item_name=_references._item_label(src_fs),
            item_guid=_references._guid_str(src_fs),
            reason=_MSENV_FEATSTRUC_UNREADABLE_REASON)]
    records: list = []
    for spec, src_feat, src_val in decision["unresolved"]:
        _drop_msenv_spec(dropped, owner_guid, owner_label, src_feat, src_val,
                         ctx=ctx)
        records.append(ReferenceDecisionRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            field_name="MsEnvFeaturesOA",
            action=ReferenceAction.REPORT_DROPPED,
            item_name=_references._item_label(
                src_val if src_val is not None else src_feat),
            item_guid=_references._guid_str(spec),
            target_guid=_references._guid_str(
                src_val if src_val is not None else src_feat),
            reason=_MSENV_FEATSTRUC_UNRESOLVABLE_REASON))
    resolved = decision["resolved"]
    resolved_complex = decision["resolved_complex"]
    if (resolved or resolved_complex) and not decision["factories_ok"]:
        _drop_msenv_field(dropped, owner_guid, owner_label, src_fs,
                          _MSENV_FEATSTRUC_UNCREATABLE_REASON, ctx=ctx)
        records.append(ReferenceDecisionRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            field_name="MsEnvFeaturesOA",
            action=ReferenceAction.REPORT_DROPPED,
            item_name=_references._item_label(src_fs),
            item_guid=_references._guid_str(src_fs),
            reason=_MSENV_FEATSTRUC_UNCREATABLE_REASON))
        return records
    src_type = getattr(src_fs, "TypeRA", None)
    if src_type is not None and (
            not (resolved or resolved_complex)
            or _resolve_msenv_type(ctx.target_handle, src_type) is None):
        _report_lost_msenv_type(None, src_fs, dropped, owner_guid,
                                owner_label, ctx=ctx)
    for src_spec, target_feat, _nested in resolved_complex:
        records.append(ReferenceDecisionRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            field_name="MsEnvFeaturesOA", action=ReferenceAction.LINK,
            item_name=_references._item_label(target_feat),
            item_guid=_references._guid_str(src_spec),
            target_guid=_references._guid_str(target_feat)))
    for src_spec, _target_feat, target_val in resolved:
        records.append(ReferenceDecisionRecord(
            owner_kind="MoAffixAllomorph", owner_guid=owner_guid,
            field_name="MsEnvFeaturesOA", action=ReferenceAction.LINK,
            item_name=_references._item_label(target_val),
            item_guid=_references._guid_str(src_spec),
            target_guid=_references._guid_str(target_val)))
    return records

# ---- US4 (T013) -- PositionRS (ordered infix-position env references) ------


def _reproduce_position_rs(src_allo, new_allo, ctx, dropped) -> None:
    """Move leg for `PositionRS` (US4, R4). Ordered reference sequence of
    `IPhEnvironment`, resolving against the SAME flat target environment
    list as `PhoneEnvRC`. Empty/absent source -> no-op: never blank a
    populated target field (FR-005/G2). Source order is preserved
    (INV-5/G5); an unresolvable middle position is reported and skipped
    without reordering the survivors; never created (G7).

    Issue #283: applies the ONE `_decide_env_links` decision (and
    Preview's planned record when present) instead of a Move twin."""
    src_positions = list(
        getattr(_cast_moaffix_allomorph(src_allo), "PositionRS", None) or [])
    if not src_positions:
        return
    _apply_env_decisions(
        _decide_env_links(src_positions, ctx),
        getattr(_cast_moaffix_allomorph(new_allo), "PositionRS", None),
        ctx, dropped,
        owner_kind="MoAffixAllomorph",
        owner_guid=_references._guid_str(src_allo),
        owner_label=_references._item_label(src_allo),
        field_name="PositionRS",
        absent_reason=lambda e: (
            f"position environment "
            f"{_references._item_label(e) or _references._guid_str(e)}"
            " not present in target"),
    )



def _plan_position_rs(src_allo, ctx, dropped) -> list:
    """Preview leg of PositionRS (#283): record the ONE `_decide_env_links`
    decision per position, in source order; Move applies these records."""
    src_positions = list(
        getattr(_cast_moaffix_allomorph(src_allo), "PositionRS", None) or [])
    if not src_positions:
        return []
    return _plan_env_decisions(
        _decide_env_links(src_positions, ctx), ctx, dropped,
        owner_kind="MoAffixAllomorph",
        owner_guid=_references._guid_str(src_allo),
        owner_label=_references._item_label(src_allo),
        field_name="PositionRS",
        absent_reason=lambda e: (
            f"position environment "
            f"{_references._item_label(e) or _references._guid_str(e)}"
            " not present in target"),
    )


# All four field names -- used to compute the not-yet-reproduced fallback set.
_MSENV_ALL_FIELDS: frozenset = frozenset(
    field_name for field_name, _shape in _MOAFFIX_MSENV_FIELDS
)


def _msenv_unreproduced_fields() -> frozenset:
    """Field names still report-dropped (reproduce leg not yet landed)."""
    return _MSENV_ALL_FIELDS - _MSENV_REPRODUCED_FIELDS


def reproduce_moaffix_msenv_data(src_allo, new_allo, ctx, tag, resolver_cache,
                                 dropped) -> None:
    """028 Move leg -- reproduce the four `MoAffixAllomorph`/`MoAffixForm`
    morphosyntactic-environment fields (`MsEnvPartOfSpeechRA`,
    `InflectionClassesRC`, `MsEnvFeaturesOA`, `PositionRS`) onto `new_allo`.

    Each field's reproduce leg is added here by US1-US4; a field whose leg has
    not yet landed is report-dropped (see the rollout invariant above), so the
    never-silent guarantee holds throughout. Vacuous for a `MoStemAllomorph`
    or an unpopulated `MoAffixAllomorph`. MUST never raise -- every per-field
    failure is caught and reported, matching this module's posture elsewhere."""
    if not _is_moaffix_allomorph(src_allo):
        return
    # --- field reproduce legs land here (US1-US4) ---
    if "MsEnvPartOfSpeechRA" in _MSENV_REPRODUCED_FIELDS:  # US1 (T007)
        _reproduce_msenv_pos_ra(
            src_allo, new_allo, ctx, tag, resolver_cache, dropped)
    if "InflectionClassesRC" in _MSENV_REPRODUCED_FIELDS:  # US2 (T009)
        _reproduce_inflection_classes_rc(
            src_allo, new_allo, ctx, tag, resolver_cache, dropped)
    if "MsEnvFeaturesOA" in _MSENV_REPRODUCED_FIELDS:  # US3 (T011)
        _reproduce_msenv_features_oa(
            src_allo, new_allo, ctx, tag, resolver_cache, dropped)
    if "PositionRS" in _MSENV_REPRODUCED_FIELDS:  # US4 (T013)
        _reproduce_position_rs(src_allo, new_allo, ctx, dropped)
    # All four legs have landed (T016); each owns its own partial-fidelity
    # report path, so there is no residual field-level report-drop stub.


def _plan_moaffix_msenv_decisions(src_allo, ctx, resolver_cache, dropped) -> list:
    """028 Preview twin of `reproduce_moaffix_msenv_data` (Principle III).

    Read-only: emits the LINK/CREATE `ReferenceDecisionRecord`s each landed
    field leg will act on (for `PlannedAction.reference_decisions`), plus the
    report-drops for fields whose leg has not yet landed -- identical drop set
    to the Move leg by construction. Returns the decision records; never
    writes."""
    records: list = []
    if not _is_moaffix_allomorph(src_allo):
        return records
    # --- field decision legs land here (US1-US4) ---
    if "MsEnvPartOfSpeechRA" in _MSENV_REPRODUCED_FIELDS:  # US1 (T007)
        records.extend(_plan_msenv_pos_ra(src_allo, ctx, dropped, resolver_cache))
    if "InflectionClassesRC" in _MSENV_REPRODUCED_FIELDS:  # US2 (T009)
        records.extend(_plan_inflection_classes_rc(
            src_allo, ctx, dropped, resolver_cache))
    if "MsEnvFeaturesOA" in _MSENV_REPRODUCED_FIELDS:  # US3 (T011)
        records.extend(_plan_msenv_features_oa(src_allo, ctx, dropped))
    if "PositionRS" in _MSENV_REPRODUCED_FIELDS:  # US4 (T013)
        records.extend(_plan_position_rs(src_allo, ctx, dropped))
    # All four legs have landed (T016); each owns its own partial-fidelity
    # report path, so there is no residual field-level report-drop stub.
    return records


def reproduce_allomorph_hung_data(src_allo, new_allo, ctx, tag, resolver_cache,
                                   dropped) -> None:
    """T029 (US3, FR-009a) -- reproduce a copied allomorph's "hung" data:
    `PhoneEnvRC` (link/report against the target's flat environment
    sequence), `StemNameRA` (link/report against the owning POS's own
    `StemNamesOC`), and any ad-hoc prohibition rule (APR) referencing it
    (reproduce only when every member is in the run's copy set, else report
    each missing member -- see `contracts/owned-object-walk.md`). Also
    reproduces the four `MoAffixAllomorph`/`MoAffixForm` MsEnv/inflection-
    class/position fields via the feature-028 dispatch seam
    (`reproduce_moaffix_msenv_data`); any field whose reproduce leg has not yet
    landed is report-dropped by that seam (never silent).

    Never creates a phonological environment or a StemName from scratch
    (contract non-goals) -- both are REPORT-only when unresolvable. Never
    raises: every per-field failure is caught and reported (or silently
    tolerated for a benign duck-typing gap), matching this module's posture
    elsewhere (`_copy_one_owned_child`/`_apply_child_refs`)."""
    _reproduce_phone_env_rc(src_allo, new_allo, ctx, dropped)
    _reproduce_stem_name_ra(src_allo, new_allo, ctx, dropped)
    _reproduce_aprs_for_allomorph(src_allo, ctx, tag, resolver_cache, dropped)
    reproduce_moaffix_msenv_data(
        src_allo, new_allo, ctx, tag, resolver_cache, dropped)


# ============================================================================
# T029/T030 Preview-mode (read-only) twin -- plan_allomorph_hung_data_decisions
# ============================================================================
#
# Mirrors `reproduce_allomorph_hung_data` exactly (same PhoneEnvRC/StemNameRA
# link-or-report logic, same APR copy-set gate) but never creates/links
# anything -- only `ReferenceDecisionRecord`s (LINK/CREATE) plus whatever
# `DroppedItemRecord`s the underlying checks already produce, for
# `PlannedAction.reference_decisions` (Principle III).


def _plan_phone_env_rc_decisions(src_allo, ctx, dropped) -> list:
    """Preview leg of PhoneEnvRC (#283): record the ONE `_decide_env_links`
    decision per member; Move applies these records."""
    src_allo = _cast_allomorph_for_hung_data(src_allo)
    src_envs = list(getattr(src_allo, "PhoneEnvRC", None) or [])
    if not src_envs:
        return []
    return _plan_env_decisions(
        _decide_env_links(src_envs, ctx), ctx, dropped,
        owner_kind="MoForm", owner_guid=_references._guid_str(src_allo),
        owner_label=_references._item_label(src_allo),
        field_name="PhoneEnvRC",
        absent_reason=lambda e: (
            f"environment {_references._item_label(e) or _references._guid_str(e)}"
            " not present in target"),
    )



def _plan_stem_name_ra_decision(src_allo, ctx, dropped) -> list:
    """Preview leg of StemNameRA (#283): record the ONE
    `_decide_stem_name_ra` decision; Move applies this record."""
    src_sn, target_sn, reason = _decide_stem_name_ra(src_allo, ctx)
    if src_sn is None:
        return []
    owner_guid = _references._guid_str(_cast_allomorph_for_hung_data(src_allo))
    owner_label = _references._item_label(src_allo)
    if target_sn is not None:
        return [_hung_record("MoForm", owner_guid, "StemNameRA",
                             ReferenceAction.LINK, src_sn, target_sn)]
    _report_owned_plan_drop(dropped, DroppedItemRecord(
        owner_kind="MoForm", owner_guid=owner_guid,
        owner_label=owner_label, field_name="StemNameRA",
        item_name=_references._item_label(src_sn),
        item_guid=_references._guid_str(src_sn), reason=reason,
    ), ctx)
    return [_hung_record("MoForm", owner_guid, "StemNameRA",
                         ReferenceAction.REPORT_DROPPED, src_sn, reason=reason)]


def _plan_aprs_for_allomorph_decisions(src_allo, ctx, resolver_cache, dropped) -> list:
    source = ctx.source_handle
    src_guid = _references._guid_str(src_allo)
    if not src_guid:
        return []
    planned_guids = resolver_cache.setdefault(_APR_PLANNED_KEY, set())
    copy_set = _get_copy_set(ctx)
    records: list = []
    for src_apr in _source_aprs(source):
        apr_guid = _references._guid_str(src_apr)
        if not apr_guid or apr_guid in planned_guids:
            continue
        member_fields = _apr_member_fields(src_apr)
        if not any(_references._guid_str(m) == src_guid for _, m in member_fields):
            continue
        _wipe_stale_apr_dropped_records(dropped, apr_guid)
        # Issue #283: same gate decision as Move (`_decide_apr_members`).
        all_present, missing = _decide_apr_members(member_fields, copy_set)
        for field_name, member in missing:
            _report_owned_plan_drop(dropped, DroppedItemRecord(
                owner_kind="MoAlloAdhocProhib", owner_guid=apr_guid, owner_label="",
                field_name=field_name, item_name=_references._item_label(member),
                item_guid=_references._guid_str(member),
                reason="member not in copy set",
            ), ctx)
        if not all_present:
            continue
        planned_guids.add(apr_guid)
        records.append(ReferenceDecisionRecord(
            owner_kind="MoAlloAdhocProhib", owner_guid=apr_guid,
            field_name="AdhocCoProhibitionsOC", action=ReferenceAction.CREATE,
            item_name="", item_guid=apr_guid,
            # Issue #283: the record carries its members so Move wires
            # exactly what Preview decided, once the growing copy set
            # contains every one (deferred, then flushed -- see
            # flush_pending_aprs).
            members=tuple(
                (field_name, _references._guid_str(member))
                for field_name, member in member_fields),
        ))
    return records


def plan_allomorph_hung_data_decisions(src_allo, ctx, resolver_cache, dropped) -> tuple:
    """T029/T030 (US3, Principle III) -- read-only twin of
    `reproduce_allomorph_hung_data`: same PhoneEnvRC/StemNameRA link-or-report
    checks and the same APR copy-set gate, but only `decide`s -- never
    links/creates. Caller contract is identical to the write path: the
    allomorph currently being planned must already be a member of
    `ctx._copy_set` before this is called.

    Feature 028: also calls `_plan_moaffix_msenv_decisions` -- the read-only
    Preview twin of `reproduce_moaffix_msenv_data`, so Preview's decision/drop
    set is identical to Move's for these 4 fields by construction (Principle
    III). Fields whose reproduce leg has not yet landed are report-dropped
    identically on both sides during the incremental rollout."""
    records: list = []
    records.extend(_plan_phone_env_rc_decisions(src_allo, ctx, dropped))
    records.extend(_plan_stem_name_ra_decision(src_allo, ctx, dropped))
    records.extend(_plan_aprs_for_allomorph_decisions(
        src_allo, ctx, resolver_cache, dropped))
    records.extend(_plan_moaffix_msenv_decisions(
        src_allo, ctx, resolver_cache, dropped))
    return tuple(records)
