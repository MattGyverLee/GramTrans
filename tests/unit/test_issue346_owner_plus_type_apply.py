"""Issue #346: TypeRA apply_reference failures must record apply_reference drops."""

from types import SimpleNamespace

from gramtrans.Lib import owned, references
from gramtrans.Lib.models import OwnedCreateKind, OwnedObjectSpec

from test_owned_object_walk import (
    _FakeLangProject,
    _FakePossibility,
    _FakeTargetList,
    _FakeTranslationFactory,
)


def _translation_spec() -> OwnedObjectSpec:
    return OwnedObjectSpec(
        owner_class="CmTranslation",
        owning_field="TranslationsOC",
        factory="ICmTranslationFactory",
        child_refs=references.field_specs_for("CmTranslation"),
        recurse=False,
        create_kind=OwnedCreateKind.OWNER_PLUS_TYPE,
        type_ref_field="TypeRA",
    )


def test_type_ra_apply_reference_type_error_records_failure_before_fallback(
    monkeypatch,
):
    fallback_type = _FakePossibility("fb-guid", "FallbackTag")
    lp = _FakeLangProject(translation_tags=_FakeTargetList([fallback_type]))
    target = SimpleNamespace(
        GetService=lambda _iface: _FakeTranslationFactory(),
        Cache=SimpleNamespace(LangProject=lp),
    )

    source_type = _FakePossibility("src-type", "SourceTag")
    src_child = SimpleNamespace(
        Guid="tr-src",
        guid="tr-src",
        TypeRA=source_type,
    )
    new_owner = SimpleNamespace(TranslationsOC=SimpleNamespace(Add=lambda *_a: None))
    ctx = SimpleNamespace(
        target_handle=target,
        source_handle=target,
        _ws_map=None,
    )
    factory = _FakeTranslationFactory()

    def _decide(*_a, **_k):
        from gramtrans.Lib.models import ReferenceAction, ReferenceDecision

        return ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=source_type,
            source_item=source_type,
        )

    def _boom(*_a, **_k):
        raise TypeError("TypeRA binding refused")

    monkeypatch.setattr(owned._references, "decide_reference", _decide)
    monkeypatch.setattr(owned._references, "apply_reference", _boom)

    dropped: list = []
    owned._create_owner_plus_type_child(
        _translation_spec(),
        src_child,
        new_owner,
        ctx,
        None,
        {},
        dropped,
        "tr-new",
        factory,
        "tr-new",
    )

    apply_drops = [d for d in dropped if "apply_reference failed" in d.reason]
    assert len(apply_drops) == 1
    assert apply_drops[0].field_name == "TypeRA"
    assert "TypeError" in apply_drops[0].reason
    subst = [d for d in dropped if d.reason.startswith("translation type unresolved")]
    assert len(subst) == 1