"""Issue #707: affix template factory.Create failure reaches exec_skips."""
from __future__ import annotations

import sys
import types

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _Coll(list):
    def Add(self, o):
        self.append(o)


class _Tpl:
    def __init__(self, guid: str):
        self.guid = guid


class _POS:
    def __init__(self, guid: str, templates=()):
        self.guid = guid
        self.AffixTemplatesOS = (
            _Coll(templates) if not isinstance(templates, _Coll) else templates
        )


class _Factory:
    def __init__(self, *, raise_on_create: Exception | None = None):
        self._raise = raise_on_create

    def Create(self, _guid):
        if self._raise is not None:
            raise self._raise
        return object()


def test_affix_template_create_failure_sinks_to_exec_skips(monkeypatch):
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoInflAffixTemplateFactory", "IMoInflAffixTemplate", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_as_pos", ident)
    monkeypatch.setattr(categories, "_iter_pos", lambda h: h.POS._poses)
    monkeypatch.setattr(categories, "_resolve_target_pos",
                        lambda *a, **k: a[0].POS._poses[0])
    monkeypatch.setattr(categories, "_run_tail_once", lambda *a, **k: None)
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        lambda *_a, **_k: None,
    )

    tpl_guid = "tpl-create-fail-707"
    pos_guid = "pos-owner-707"
    src_tpl = _Tpl(tpl_guid)
    src_pos = _POS(pos_guid, [src_tpl])
    tgt_pos = _POS(pos_guid, [])
    bad_factory = _Factory(raise_on_create=RuntimeError("duplicate guid collision"))

    def _get_factory(_iface):
        return bad_factory

    cache = types.SimpleNamespace(DefaultAnalWs="en")
    src = types.SimpleNamespace(
        POS=types.SimpleNamespace(_poses=[src_pos]),
        MorphRules=types.SimpleNamespace(
            GetSyncableProperties=lambda _t: {},
        ),
    )
    tgt = types.SimpleNamespace(
        Cache=cache,
        POS=types.SimpleNamespace(_poses=[tgt_pos]),
        GetFactory=_get_factory,
        MorphRules=types.SimpleNamespace(ApplySyncableProperties=lambda *_a, **_k: None),
    )

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-707",
        started_at="2026-12-24T20:52:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    action = PlannedAction(
        category=GrammarCategory.AFFIX_TEMPLATES,
        source_guid=tpl_guid,
        intended_target_guid=tpl_guid,
        summary="x",
    )

    result = categories.affix_templates_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIX_TEMPLATES
    assert sk.source_guid == tpl_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "IMoInflAffixTemplateFactory" in sk.detail


def test_affix_template_create_failure_reraises_when_exec_skips_unwired(monkeypatch):
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoInflAffixTemplateFactory", "IMoInflAffixTemplate", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_as_pos", ident)
    monkeypatch.setattr(categories, "_iter_pos", lambda h: h.POS._poses)
    monkeypatch.setattr(categories, "_resolve_target_pos",
                        lambda *a, **k: a[0].POS._poses[0])
    monkeypatch.setattr(categories, "_run_tail_once", lambda *a, **k: None)

    tpl_guid = "tpl-create-fail-707b"
    pos_guid = "pos-owner-707b"
    src_tpl = _Tpl(tpl_guid)
    src_pos = _POS(pos_guid, [src_tpl])
    tgt_pos = _POS(pos_guid, [])
    bad_factory = _Factory(raise_on_create=RuntimeError("boom"))

    def _get_factory(_iface):
        return bad_factory

    cache = types.SimpleNamespace(DefaultAnalWs="en")
    src = types.SimpleNamespace(POS=types.SimpleNamespace(_poses=[src_pos]))
    tgt = types.SimpleNamespace(
        Cache=cache,
        POS=types.SimpleNamespace(_poses=[tgt_pos]),
        GetFactory=_get_factory,
    )
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-707b",
        started_at="2026-12-24T20:52:01",
    )
    action = PlannedAction(
        category=GrammarCategory.AFFIX_TEMPLATES,
        source_guid=tpl_guid,
        intended_target_guid=tpl_guid,
        summary="x",
    )

    try:
        categories.affix_templates_execute_action(action, ctx, WSMapping(), None)
    except RuntimeError as e:
        assert "IMoInflAffixTemplateFactory" in str(e)
    else:
        raise AssertionError("expected RuntimeError when exec_skips unwired")