"""Issue #749: reference REPORT_DROPPED must reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from gramtrans.Lib import references
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    ReferenceCardinality,
    ReferenceFieldSpec,
    SkipReason,
)


class _FakePossibility:
    def __init__(self, guid, name=""):
        self.Guid = guid
        self.guid = guid
        self.Name = name


def test_decide_reference_throwaway_dropped_routes_to_exec_skips():
    guid = "dddddddd-dddd-dddd-dddd-dddddddddddd"
    source_item = _FakePossibility(guid, name="missing-list")
    spec = ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="SenseTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: None,
    )
    exec_skips: list = []
    ctx = type(
        "Ctx",
        (),
        {
            "_exec_skips": exec_skips,
            "_closure_category": GrammarCategory.STEMS,
        },
    )()
    throwaway: list = []

    decision = references.decide_reference(
        source_item,
        object(),
        spec,
        {},
        dropped=throwaway,
        context=ctx,
    )

    assert decision is not None
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert throwaway == []
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SenseTypeRA" in skip.detail
    assert "target list absent" in skip.detail