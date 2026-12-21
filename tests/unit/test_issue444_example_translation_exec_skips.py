"""Issue #444: example translation drops reach exec_skips when dropped is unwired."""
from __future__ import annotations

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, RunContext, SkipReason

from test_issue313_example_sync_rejections import (
    KNOWN,
    _ExampleOps,
    _setup,
    _tr,
)
from test_issue318_untyped_example_translations import _LegacyExampleOps
from test_owned_object_walk import _FakeExample, _NewSense


def _ctx_exec_skips_only(source, target) -> RunContext:
    ctx = RunContext(
        source_handle=source,
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=target,
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261219-105200",
        started_at="2026-12-19T10:52:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    return ctx


def test_untyped_translation_loss_reaches_exec_skips_without_drop_collector():
    ex = _FakeExample(
        "ex",
        translations=(
            _tr("untyped", None),
            _tr("typed", KNOWN),
        ),
    )
    src_sense, target, template_ctx = _setup([ex])
    ctx = _ctx_exec_skips_only(template_ctx.source_handle, target)
    target.Examples = _LegacyExampleOps(known=(KNOWN,))
    new_sense = _NewSense()
    owned.walk_owned_children(src_sense, new_sense, ctx, "tag", {}, dropped=None)

    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.SENSE
    assert skip.source_guid == "untyped"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "TranslationsOC" in skip.detail
    assert "example translation without type not copied" in skip.detail


def test_drop_collector_unchanged_for_untyped_translation():
    ex = _FakeExample(
        "ex",
        translations=(
            _tr("untyped", None),
            _tr("typed", KNOWN),
        ),
    )
    src_sense, target, ctx = _setup([ex])
    target.Examples = _LegacyExampleOps(known=(KNOWN,))
    dropped: list = []
    new_sense = _NewSense()
    owned.walk_owned_children(src_sense, new_sense, ctx, "tag", {}, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "TranslationsOC"
    assert "example translation without type not copied" in dropped[0].reason