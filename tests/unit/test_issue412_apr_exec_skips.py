"""Issue #412: APR hung-data drops reach exec_skips when `dropped` is unwired."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _obj(guid, **attrs):
    return SimpleNamespace(guid=guid, Guid=guid, ClassName="MoAffixAllomorph", **attrs)


def _apr(apr_guid, first_guid, second_guid):
    first = _obj(first_guid)
    second = _obj(second_guid)
    return SimpleNamespace(
        guid=apr_guid,
        Guid=apr_guid,
        ClassName="MoAlloAdhocProhib",
        FirstAllomorphRA=first,
        RestOfAllosRS=[second],
        AllomorphsRS=[],
    )


def _ctx(exec_skips, *, copy_set=None):
    lang = SimpleNamespace(
        MorphologicalDataOA=SimpleNamespace(
            AdhocCoProhibitionsOC=SimpleNamespace(Add=lambda _o: None)))
    return SimpleNamespace(
        source_handle=SimpleNamespace(),
        target_handle=SimpleNamespace(Cache=SimpleNamespace(
            LangProject=lang, DefaultAnalWs=1)),
        _exec_skips=exec_skips,
        _copy_set=copy_set or {},
    )


def test_apr_member_missing_reaches_exec_skips(monkeypatch):
    monkeypatch.setattr(owned, "_source_aprs", lambda _s: [
        _apr("apr-1", "allo-a", "allo-missing")])
    monkeypatch.setattr(
        owned, "_apr_member_fields",
        lambda apr: [
            ("FirstAllomorphRA", apr.FirstAllomorphRA),
            ("RestOfAllosRS", apr.RestOfAllosRS[0]),
        ])
    exec_skips: list = []
    ctx = _ctx(exec_skips, copy_set={"allo-a": _obj("allo-a")})
    owned._reproduce_aprs_for_allomorph(
        _obj("allo-a"), ctx, "tag", {}, None)
    assert len(exec_skips) == 1
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert exec_skips[0].category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert "member not in copy set" in exec_skips[0].detail


def test_apr_create_failure_reaches_exec_skips(monkeypatch):
    def _boom(*_a, **_k):
        raise RuntimeError("factory refused")

    monkeypatch.setattr(owned, "_source_aprs", lambda _s: [
        _apr("apr-1", "allo-a", "allo-b")])
    monkeypatch.setattr(
        owned, "_apr_member_fields",
        lambda apr: [
            ("FirstAllomorphRA", apr.FirstAllomorphRA),
            ("RestOfAllosRS", apr.RestOfAllosRS[0]),
        ])
    monkeypatch.setattr(owned, "_get_owned_factory", lambda *_a: SimpleNamespace(
        Create=_boom))
    exec_skips: list = []
    copy_set = {"allo-a": _obj("allo-a"), "allo-b": _obj("allo-b")}
    ctx = _ctx(exec_skips, copy_set=copy_set)
    owned._reproduce_aprs_for_allomorph(
        _obj("allo-a"), ctx, "tag", {}, None)
    assert len(exec_skips) == 1
    assert "create failed" in exec_skips[0].detail
    assert exec_skips[0].category == GrammarCategory.ADHOC_COMPOUND_RULES


def test_wired_dropped_unchanged(monkeypatch):
    monkeypatch.setattr(owned, "_source_aprs", lambda _s: [
        _apr("apr-1", "allo-a", "allo-missing")])
    monkeypatch.setattr(
        owned, "_apr_member_fields",
        lambda apr: [
            ("FirstAllomorphRA", apr.FirstAllomorphRA),
            ("RestOfAllosRS", apr.RestOfAllosRS[0]),
        ])
    dropped: list = []
    ctx = _ctx([], copy_set={"allo-a": _obj("allo-a")})
    ctx._exec_skips = None  # collector path; wired exec_skips wins (#727)
    owned._plan_aprs_for_allomorph_decisions(
        _obj("allo-a"), ctx, {}, dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "RestOfAllosRS"