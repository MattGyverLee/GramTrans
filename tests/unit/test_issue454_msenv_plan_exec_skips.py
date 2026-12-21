"""Issue #454: Preview MsEnv plan legs reach exec_skips when dropped is unwired."""
from types import SimpleNamespace

import test_028_affix_msenv_reproduction as t28

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _ctx_with_exec_skips(target):
    exec_skips: list = []
    ctx = t28._FakeCtx(target)
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    return ctx, exec_skips


def test_plan_infl_class_out_of_closure_reaches_exec_skips():
    src_pos = t28._FakePOS("pos-absent")
    src_class = t28._FakeInflClass("ic-orphan", owner=src_pos)
    target, _ = t28._make_target(pos=[], with_factory=False, infl_class_factory=True)
    src_allo = t28._FakeAffixAllomorph("allo-ic-3", inflection_classes=[src_class])
    ctx, exec_skips = _ctx_with_exec_skips(target)

    owned._plan_inflection_classes_rc(src_allo, ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "allo-ic-3"
    assert "InflectionClassesRC" in sk.detail
    assert "ic-orphan" in sk.detail or "ic-orph" in sk.detail.lower()


def test_plan_infl_class_still_appends_local_dropped():
    src_pos = t28._FakePOS("pos-absent")
    src_class = t28._FakeInflClass("ic-orphan", owner=src_pos)
    target, _ = t28._make_target(pos=[], with_factory=False, infl_class_factory=True)
    src_allo = t28._FakeAffixAllomorph("allo-ic-3", inflection_classes=[src_class])
    dropped: list = []
    ctx = t28._FakeCtx(target)

    owned._plan_inflection_classes_rc(src_allo, ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "InflectionClassesRC"


def test_plan_position_missing_env_reaches_exec_skips():
    present = SimpleNamespace(guid="env-present", Guid="env-present", ClassName="IPhEnvironment")
    missing = SimpleNamespace(guid="env-missing", Guid="env-missing", ClassName="IPhEnvironment")
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[present]),
    )
    target = SimpleNamespace(Cache=SimpleNamespace(LangProject=lang))
    src_allo = t28._FakeAffixAllomorph("allo-pos", positions=[missing])
    ctx, exec_skips = _ctx_with_exec_skips(target)

    owned._plan_position_rs(src_allo, ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.category == GrammarCategory.PH_ENVIRONMENT
    assert "PositionRS" in sk.detail


def test_plan_position_still_appends_local_dropped():
    missing = SimpleNamespace(guid="env-missing", Guid="env-missing", ClassName="IPhEnvironment")
    lang = SimpleNamespace(PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[]))
    target = SimpleNamespace(Cache=SimpleNamespace(LangProject=lang))
    src_allo = t28._FakeAffixAllomorph("allo-pos", positions=[missing])
    dropped: list = []
    ctx = t28._FakeCtx(target)

    owned._plan_position_rs(src_allo, ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "PositionRS"