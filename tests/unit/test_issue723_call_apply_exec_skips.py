"""Issue #723: categories._call_apply_reference drops reach exec_skips without _dropped."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    ReferenceDecision,
    RunContext,
    SkipReason,
)


def _ctx_exec_skips_only() -> RunContext:
    ctx = RunContext(
        source_handle=object(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=object(),
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261225-045300",
        started_at="2026-12-25T04:53:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    object.__setattr__(ctx, "_closure_category", GrammarCategory.STEMS)
    return ctx


def test_call_apply_reference_failure_reaches_exec_skips(monkeypatch):
    from gramtrans.Lib import references as _references

    spec = SimpleNamespace(field_name="PublishIn")
    item = SimpleNamespace(guid="item-1", Guid="item-1")
    decision = ReferenceDecision(
        action=ReferenceAction.LINK, target_item=item, source_item=item)
    src_entry = SimpleNamespace(guid="entry-1", Guid="entry-1")
    ctx = _ctx_exec_skips_only()

    def _boom(*_a, **_k):
        raise TypeError("binding refused")

    monkeypatch.setattr(_references, "apply_reference", _boom)

    categories._call_apply_reference(
        _references,
        decision,
        ctx.target_handle,
        src_entry,
        spec,
        {},
        None,
        None,
        ctx.source_handle,
        [],
        "LexEntry",
        "entry-1",
        src_entry,
        ctx,
    )

    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.STEMS
    assert skip.source_guid == "entry-1"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "PublishIn" in skip.detail
    assert "apply_reference failed" in skip.detail


def test_apply_reference_fields_failure_still_wires_explicit_dropped(monkeypatch):
    from gramtrans.Lib import references as _references

    spec = SimpleNamespace(field_name="StatusRA")
    item = SimpleNamespace(guid="st-1", Guid="st-1")
    src_entry = SimpleNamespace(guid="entry-1", Guid="entry-1")
    dropped: list = []

    def _fake_decide(*_a, **_k):
        return ReferenceDecision(
            action=ReferenceAction.LINK, target_item=item, source_item=item)

    def _boom(*_a, **_k):
        raise TypeError("binding refused")

    monkeypatch.setattr(_references, "decide_reference", _fake_decide)
    monkeypatch.setattr(_references, "apply_reference", _boom)

    categories._call_apply_reference(
        _references,
        _fake_decide(),
        object(),
        src_entry,
        spec,
        {},
        None,
        None,
        None,
        dropped,
        "LexEntry",
        "entry-1",
        src_entry,
        None,
    )

    assert len(dropped) == 1
    assert dropped[0].field_name == "StatusRA"
    assert "apply_reference failed" in dropped[0].reason