"""Issue #727: throwaway dropped=[] must not hide owned append helpers when exec_skips wired."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    RunContext,
    SkipReason,
)


def _ctx_exec_skips_only(*, closure_category=GrammarCategory.STEMS) -> RunContext:
    ctx = RunContext(
        source_handle=object(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=object(),
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261225-195300",
        started_at="2026-12-25T19:53:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    object.__setattr__(ctx, "_closure_category", closure_category)
    return ctx


def test_append_owned_drop_reaches_exec_skips_with_throwaway_dropped():
    ctx = _ctx_exec_skips_only(closure_category=GrammarCategory.AFFIXES)
    rec = DroppedItemRecord(
        owner_kind="MoAffixAllomorph",
        owner_guid="a1",
        owner_label="allo",
        field_name="StemNameRA",
        item_name="stem",
        item_guid="s1",
        reason="stem name unresolved",
    )
    owned._append_owned_drop([], rec, ctx)
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.AFFIXES
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "StemNameRA" in skip.detail


def test_append_owned_report_reaches_exec_skips_with_throwaway_dropped():
    ctx = _ctx_exec_skips_only(closure_category=GrammarCategory.SENSE)
    rec = DroppedItemRecord(
        owner_kind="CmTranslation",
        owner_guid="t1",
        owner_label="ex",
        field_name="TranslationsOC",
        item_name="t1",
        item_guid="t1",
        reason="example translation without type not copied",
    )
    owned._append_owned_report([], rec, ctx)
    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].category is GrammarCategory.SENSE
    assert "TranslationsOC" in ctx._exec_skips[0].detail


def test_subsense_categories_import_reaches_exec_skips_with_throwaway_dropped(
    monkeypatch,
):
    monkeypatch.setattr(owned, "_lazy_import_categories", lambda: (_ for _ in ()).throw(
        ImportError("injected")))
    ctx = _ctx_exec_skips_only()
    src = SimpleNamespace(Guid="sub-1", guid="sub-1", Gloss="child")
    owned._apply_full_sense_reference_fields(
        "LexSense", src, SimpleNamespace(), ctx, None, {}, [])
    assert len(ctx._exec_skips) == 1
    assert "categories import failed" in ctx._exec_skips[0].detail