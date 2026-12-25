"""Issue #408: owned collection / write-failure drops reach exec_skips when
`dropped` is unwired."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _obj(guid, **attrs):
    return SimpleNamespace(guid=guid, Guid=guid, ClassName="MoAffixAllomorph", **attrs)


def _ctx(exec_skips, *, closure_category=GrammarCategory.AFFIXES):
    env = _obj("item")
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[env]),
        MorphologicalDataOA=SimpleNamespace(AdhocCoProhibitionsOC=SimpleNamespace(
            Add=lambda _o: None)))
    ns = SimpleNamespace(
        target_handle=SimpleNamespace(Cache=SimpleNamespace(
            LangProject=lang, DefaultAnalWs=1)),
        _exec_skips=exec_skips,
    )
    if closure_category is not None:
        ns._closure_category = closure_category
    return ns


def test_unresolved_phone_env_reaches_exec_skips():
    exec_skips: list = []
    ctx = _ctx(exec_skips, closure_category=None)
    missing = _obj("missing-env")
    owned._reproduce_phone_env_rc(
        _obj("allo", PhoneEnvRC=[missing]),
        _obj("allo", PhoneEnvRC=[]),
        ctx,
        None,
    )
    assert len(exec_skips) == 1
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert exec_skips[0].category == GrammarCategory.PH_ENVIRONMENT
    assert "PhoneEnvRC" in exec_skips[0].detail


def test_failed_link_reaches_exec_skips(monkeypatch):
    def _boom(*_a, **_k):
        raise RuntimeError("LCM refused the write")

    class _Refusing(list):
        Add = staticmethod(_boom)

    monkeypatch.setattr(owned, "_resolve_or_create_infl_class",
                        lambda *_a: _obj("item"))
    exec_skips: list = []
    ctx = _ctx(exec_skips)
    owned._reproduce_inflection_classes_rc(
        _obj("allo", InflectionClassesRC=[_obj("item")]),
        _obj("allo", InflectionClassesRC=_Refusing()),
        ctx,
        "tag",
        {},
        None,
    )
    assert len(exec_skips) == 1
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "write failed" in exec_skips[0].detail


def test_wired_dropped_unchanged(monkeypatch):
    monkeypatch.setattr(owned, "_resolve_or_create_infl_class", lambda *_a: None)
    dropped: list = []
    ctx = _ctx([])
    del ctx._exec_skips
    owned._reproduce_inflection_classes_rc(
        _obj("allo", InflectionClassesRC=[_obj("ic")]),
        _obj("allo"),
        ctx,
        "tag",
        {},
        dropped,
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "InflectionClassesRC"