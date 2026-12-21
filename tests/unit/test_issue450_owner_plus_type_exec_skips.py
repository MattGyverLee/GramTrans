"""Issue #450: OWNER_PLUS_TYPE type-policy drops reach exec_skips when dropped is unwired."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import (
    GrammarCategory,
    OwnedCreateKind,
    OwnedObjectSpec,
    ReferenceCardinality,
    ReferenceFieldSpec,
    RunContext,
    SkipReason,
)

from test_owned_object_walk import (
    _FakeExample,
    _FakeOwningCollection,
    _FakeTranslation,
    _FakeTranslationFactory,
)


def _type_spec(target_list):
    return ReferenceFieldSpec(
        owner_class="CmTranslation",
        field_name="TypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda _t: target_list,
        hierarchical=False,
    )


def _owner_plus_type_spec():
    return OwnedObjectSpec(
        owner_class="CmTranslation",
        owning_field="TranslationsOC",
        factory="ICmTranslationFactory",
        create_kind=OwnedCreateKind.OWNER_PLUS_TYPE,
        type_ref_field="TypeRA",
        child_refs=(_type_spec(None),),
    )


def _ctx_exec_skips_only(target) -> RunContext:
    ctx = RunContext(
        source_handle=SimpleNamespace(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=target,
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261219-135200",
        started_at="2026-12-19T13:52:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    return ctx


def _target_with_types(items=()):
    fallback = items[0] if items else None
    tag_list = SimpleNamespace(PossibilitiesOS=list(items))
    return SimpleNamespace(TranslationTagsOA=tag_list), fallback


def test_type_substitution_reaches_exec_skips_without_drop_collector():
    fallback = SimpleNamespace(Guid="fallback-type", Name="Free")
    target, _ = _target_with_types([fallback])
    spec = _owner_plus_type_spec()
    spec = OwnedObjectSpec(
        owner_class=spec.owner_class,
        owning_field=spec.owning_field,
        factory=spec.factory,
        create_kind=spec.create_kind,
        type_ref_field=spec.type_ref_field,
        child_refs=(_type_spec(target.TranslationTagsOA),),
    )
    src_tr = _FakeTranslation("tr-guid", type_ra=None)
    new_ex = _FakeExample("ex-guid")
    new_ex.TranslationsOC = _FakeOwningCollection()
    ctx = _ctx_exec_skips_only(target)
    factory = _FakeTranslationFactory()

    result = owned._create_owner_plus_type_child(
        spec, src_tr, new_ex, ctx, "tag", {}, None, "tr-guid", factory, "tr-guid",
    )

    assert result is not None
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.SENSE
    assert skip.source_guid == "tr-guid"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "TypeRA" in skip.detail
    assert "translation type unresolved; substituted" in skip.detail


def test_no_target_type_reaches_exec_skips_without_drop_collector():
    target, _ = _target_with_types([])
    spec = _owner_plus_type_spec()
    spec = OwnedObjectSpec(
        owner_class=spec.owner_class,
        owning_field=spec.owning_field,
        factory=spec.factory,
        create_kind=spec.create_kind,
        type_ref_field=spec.type_ref_field,
        child_refs=(_type_spec(target.TranslationTagsOA),),
    )
    src_tr = _FakeTranslation("tr-guid", type_ra=None)
    new_ex = _FakeExample("ex-guid")
    ctx = _ctx_exec_skips_only(target)
    factory = _FakeTranslationFactory()

    result = owned._create_owner_plus_type_child(
        spec, src_tr, new_ex, ctx, "tag", {}, None, "tr-guid", factory, "tr-guid",
    )

    assert result is None
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert "TranslationsOC" in skip.detail
    assert "no translation type available in target" in skip.detail


def test_substitution_drop_collector_unchanged():
    fallback = SimpleNamespace(Guid="fallback-type", Name="Free")
    target, _ = _target_with_types([fallback])
    spec = _owner_plus_type_spec()
    spec = OwnedObjectSpec(
        owner_class=spec.owner_class,
        owning_field=spec.owning_field,
        factory=spec.factory,
        create_kind=spec.create_kind,
        type_ref_field=spec.type_ref_field,
        child_refs=(_type_spec(target.TranslationTagsOA),),
    )
    src_tr = _FakeTranslation("tr-guid", type_ra=None)
    new_ex = _FakeExample("ex-guid")
    new_ex.TranslationsOC = _FakeOwningCollection()
    ctx = RunContext(
        source_handle=SimpleNamespace(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=target,
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261219-135201",
        started_at="2026-12-19T13:52:01",
    )
    dropped: list = []

    owned._create_owner_plus_type_child(
        spec, src_tr, new_ex, ctx, "tag", {}, dropped, "tr-guid",
        _FakeTranslationFactory(), "tr-guid",
    )

    assert len(dropped) == 1
    assert dropped[0].field_name == "TypeRA"
    assert "substituted" in dropped[0].reason