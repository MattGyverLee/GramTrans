"""Issue #725: throwaway dropped=[] must not hide owned losses when exec_skips wired."""
from __future__ import annotations

import builtins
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


def _ctx_exec_skips_only() -> RunContext:
    ctx = RunContext(
        source_handle=object(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=object(),
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261225-055100",
        started_at="2026-12-25T05:51:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    object.__setattr__(ctx, "_closure_category", GrammarCategory.STEMS)
    return ctx


def test_apply_reference_failure_reaches_exec_skips_with_throwaway_dropped(monkeypatch):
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
        (spec,), src_child, new_child, ctx, None, {}, dropped=[])

    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.STEMS
    assert skip.source_guid == "ex-1"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "PublishIn" in skip.detail
    assert "apply_reference failed" in skip.detail


def test_categories_import_failure_reaches_exec_skips_with_throwaway_dropped(
    monkeypatch,
):
    spec = types.SimpleNamespace(
        owner_class="LexExampleSentence",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.COLLECTION,
    )
    item = types.SimpleNamespace(guid="item-1", Guid="item-1")
    src_child = types.SimpleNamespace(guid="ex-1", Guid="ex-1", PublishIn=[item])
    coll = types.SimpleNamespace(Add=lambda *_a, **_k: None)
    new_child = types.SimpleNamespace(PublishIn=coll)
    ctx = _ctx_exec_skips_only()
    resolved = types.SimpleNamespace(guid="tgt-1", Guid="tgt-1")

    def _decide(*_a, **_k):
        return ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=resolved,
            source_item=item,
        )

    def _apply(*_a, **_k):
        return resolved

    real_import = builtins.__import__

    def _import_block_categories(name, globals=None, locals=None,
                                 fromlist=(), level=0):
        if level > 0 and fromlist and "categories" in fromlist:
            raise ImportError("categories unavailable")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _import_block_categories)
    monkeypatch.setattr(owned._references, "decide_reference", _decide)
    monkeypatch.setattr(owned._references, "apply_reference", _apply)
    owned._apply_child_refs(
        (spec,), src_child, new_child, ctx, None, {}, dropped=[])

    assert len(ctx._exec_skips) == 1
    assert "categories import failed" in ctx._exec_skips[0].detail
    assert "reference collection" in ctx._exec_skips[0].detail