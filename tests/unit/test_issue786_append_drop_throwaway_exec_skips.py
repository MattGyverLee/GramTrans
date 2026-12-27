"""Issue #786 -- categories drop helper respects exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def _sample_record() -> DroppedItemRecord:
    return DroppedItemRecord(
        owner_kind="LexEntry",
        owner_guid="entry-guid-786",
        owner_label="entry",
        field_name="AlternateFormsOS",
        item_name="MoAffixProcess",
        item_guid="proc-guid-786",
        reason="process graph blocked at plan time",
    )


def test_append_dropped_once_or_exec_skip_throwaway_list_routes_to_exec_skips():
    exec_skips: list = []
    ctx = type(
        "Ctx",
        (),
        {
            "_exec_skips": exec_skips,
            "_closure_category": GrammarCategory.AFFIXES,
        },
    )()

    categories._append_dropped_once_or_exec_skip([], _sample_record(), ctx)

    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert skip.category == GrammarCategory.AFFIXES
    assert "AlternateFormsOS" in skip.detail


def test_append_dropped_once_or_exec_skip_still_appends_explicit_local_list():
    dropped: list = []

    categories._append_dropped_once_or_exec_skip(
        dropped, _sample_record(), context=None)

    assert len(dropped) == 1
    assert dropped[0].item_guid == "proc-guid-786"