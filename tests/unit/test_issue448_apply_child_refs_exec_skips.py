"""Issue #448: owned child ref drops reach exec_skips when dropped is unwired."""
from __future__ import annotations

import types

from gramtrans.Lib import owned
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    ReferenceCardinality,
    ReferenceDecision,
    RunContext,
    SkipReason,
)

from test_issue132_ref_collection_add import (
    _FakePossibility,
    _RaiseOnAddCollection,
)


def _ctx_exec_skips_only() -> RunContext:
    ctx = RunContext(
        source_handle=object(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=object(),
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261219-125100",
        started_at="2026-12-19T12:51:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    object.__setattr__(ctx, "_closure_category", GrammarCategory.SENSE)
    return ctx


def test_apply_reference_failure_reaches_exec_skips(monkeypatch):
    spec = types.SimpleNamespace(
        owner_class="LexExampleSentence",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.ATOMIC,
    )
    src_child = types.SimpleNamespace(
        Guid="ex-1", guid="ex-1", PublishIn=types.SimpleNamespace(),
    )
    new_child = types.SimpleNamespace(PublishIn=None)
    ctx = _ctx_exec_skips_only()

    def _decide(*_a, **_k):
        item = types.SimpleNamespace(guid="x")
        return ReferenceDecision(
            action=ReferenceAction.LINK, target_item=item, source_item=item)

    def _boom(*_a, **_k):
        raise TypeError("binding refused")

    monkeypatch.setattr(owned._references, "decide_reference", _decide)
    monkeypatch.setattr(owned._references, "apply_reference", _boom)
    owned._apply_child_refs(
        (spec,), src_child, new_child, ctx, None, {}, dropped=None)

    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.SENSE
    assert skip.source_guid == "ex-1"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "PublishIn" in skip.detail
    assert "apply_reference failed" in skip.detail


def test_collection_add_failure_reaches_exec_skips(monkeypatch):
    pub = _FakePossibility("eeeeeeee-0000-0000-0000-eeeeeeeeeeee", name="Vernacular")
    src_child = types.SimpleNamespace(
        ClassName="LexExampleSentence",
        Guid="ex-1",
        guid="ex-1",
        DoNotPublishInRC=[pub],
    )
    new_child = types.SimpleNamespace(DoNotPublishInRC=_RaiseOnAddCollection())
    ctx = _ctx_exec_skips_only()
    spec = owned._EXAMPLE_REF_SPECS[1]

    def _decide(*_a, **_k):
        return ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=pub,
            source_item=pub,
        )

    monkeypatch.setattr(owned._references, "decide_reference", _decide)
    monkeypatch.setattr(owned._references, "apply_reference", lambda *_a, **_k: pub)
    owned._apply_child_refs(
        (spec,), src_child, new_child, ctx, None, {}, dropped=None)

    assert len(ctx._exec_skips) == 1
    assert "DoNotPublishInRC" in ctx._exec_skips[0].detail
    assert "WRITE_FAILED" in ctx._exec_skips[0].detail
    assert "TypeError" in ctx._exec_skips[0].detail


def test_cyclic_drop_record_routes_to_exec_skips():
    from gramtrans.Lib.models import DroppedItemRecord

    ctx = _ctx_exec_skips_only()
    owned._report_owned_child_ref_drop(
        None,
        DroppedItemRecord(
            owner_kind="LexSense",
            owner_guid="parent-1",
            owner_label="parent",
            field_name="SensesOS",
            item_name="child",
            item_guid="child-1",
            reason="cyclic owned-object reference",
        ),
        ctx,
    )
    assert len(ctx._exec_skips) == 1
    assert "SensesOS" in ctx._exec_skips[0].detail
    assert "cyclic owned-object reference" in ctx._exec_skips[0].detail