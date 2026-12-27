"""Issue #685: natural-class shell _create_with_guid failure reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _SrcNc:
    ClassName = "PhNCSegments"


def test_create_with_guid_failure_sinks_to_exec_skips(monkeypatch):
    exec_skips: list = []
    ctx = RunContext(
        source_handle=SimpleNamespace(
            NaturalClasses=SimpleNamespace(GetAll=lambda: [_SrcNc()]),
        ),
        source_project_name="Src",
        source_project_path="/s",
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(
                LangProject=SimpleNamespace(
                    PhonologicalDataOA=SimpleNamespace(NaturalClassesOS=[]),
                ),
            ),
        ),
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-685",
        started_at="2026-12-24T09:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    nc_guid = "nc-create-fail-685"
    create_msg = (
        "Factory IPhNCSegmentsFactory Create(Guid) failed for GUID "
        f"{nc_guid}: duplicate guid"
    )

    monkeypatch.setattr(categories, "_guid_str_from", lambda _r: nc_guid)

    def _raise_create(*_a, **_k):
        raise RuntimeError(create_msg)

    monkeypatch.setattr(categories, "_create_with_guid", _raise_create)

    lcm_mock = MagicMock()
    lcm_mock.ICmObject.return_value = SimpleNamespace(ClassName="PhNCSegments")
    lcm_mock.IPhNCSegmentsFactory = object()
    lcm_mock.IPhNCFeaturesFactory = object()

    action = PlannedAction(
        category=GrammarCategory.NATURAL_CLASSES,
        source_guid=nc_guid,
        intended_target_guid=nc_guid,
        summary="natural class",
    )

    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        outcome = categories.natural_classes_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.NATURAL_CLASSES
    assert skip.source_guid == nc_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert create_msg in skip.detail