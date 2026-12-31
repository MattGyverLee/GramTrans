"""Issue #286 -- one Preview/Move narration seam.

`Lib/narration.py` composes operator text section by section (summary,
Preview extra sections under the #164 safe wrapper, dropped, relocated)
so CLI/wizard/stats-panel stop stitching two channels. Rendered text is
preserved: the summary embeds exactly the dropped/relocated lines the
seam exposes standalone (the GUI stats panel now renders those too --
previously CLI-only).
"""
from __future__ import annotations

from gramtrans.Lib import narration, preview
from gramtrans.Lib.models import (
    DroppedItemRecord, RunContext, RunMode, RunPlan, Selection, WSMapping,
)
from gramtrans.Lib.report import RunReport, render_text_summary


def _plan():
    ctx = RunContext(
        source_handle=object(), source_project_name="Src",
        source_project_path="src.fwdata", target_handle=object(),
        target_project_name="Tgt", target_project_path="tgt.fwdata",
        run_id="GT-test", started_at="2026-12-31T00:00:00")
    return RunPlan(context=ctx, selection=Selection(categories={}),
                   ws_mapping=WSMapping(entries=()))


def _record(**kw):
    base = dict(owner_kind="LexSense", owner_guid="12345678-abcd",
                owner_label="wash", field_name="SenseTypeRA",
                item_name="Water", item_guid="dddddddd-0000",
                reason="shared-default diverged")
    base.update(kw)
    return DroppedItemRecord(**base)


def _report():
    return RunReport.build_from_plan(
        _plan(), RunMode.MOVE,
        extra_dropped_items=(
            _record(),
            _record(field_name="Gloss", item_name="ciel",
                    reason="relocated: written in en", relocated=True),
        ))


def test_narrate_report_sections_match_summary_bytes():
    report = _report()
    n = narration.narrate(report=report)
    assert n.summary_lines == tuple(render_text_summary(report))
    # Dropped/relocated sections appear verbatim inside the summary.
    for line in n.dropped_lines + n.relocated_lines:
        assert line in n.summary_lines
    assert any("Dropped references" in ln for ln in n.dropped_lines)
    assert any("different writing system" in ln for ln in n.relocated_lines)
    # Relocated is not in the dropped section (#169 separation preserved).
    assert not any("ciel" in ln for ln in n.dropped_lines)


def test_narrate_plan_extra_lines_and_warning_contract():
    plan = _plan()
    n = narration.narrate(plan=plan, render_extra=lambda p: ("  extra",))
    assert n.extra_lines == ("  extra",)
    assert n.warning == ""
    assert n.preview_detail_lines == ("  extra",)

    def _boom(p):
        raise RuntimeError("renderer broke")
    n2 = narration.narrate(plan=plan, render_extra=_boom)
    assert n2.extra_lines == ()
    assert "Preview detail lines could not be rendered" in n2.warning
    assert "RuntimeError: renderer broke" in n2.warning
    assert n2.preview_detail_lines == ("[WARN] " + n2.warning,)


def test_preview_wrappers_delegate_to_narration():
    plan = _plan()
    lines, warning = preview.safe_preview_extra_lines(
        plan, lambda p: ("  x",))
    assert (lines, warning) == (("  x",), "")
    assert preview.preview_extra_lines_or_warning(
        plan, lambda p: ("  x",)) == ("  x",)
    # Default renderer path (real plan, empty) does not raise.
    lines, warning = preview.safe_preview_extra_lines(plan)
    assert warning == ""


def test_narrate_empty_is_empty():
    n = narration.narrate()
    assert n.summary_lines == n.extra_lines == ()
    assert n.dropped_lines == n.relocated_lines == ()
    assert n.warning == ""
