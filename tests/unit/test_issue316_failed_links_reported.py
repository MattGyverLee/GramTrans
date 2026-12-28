"""Issue #316: an item that resolved in the target but could not be written
emits a drop record. Failures raise `RuntimeError`, standing in for the .NET
exceptions a live LCM write raises."""
from types import SimpleNamespace

import pytest

from gramtrans.Lib import owned


def _boom(*_a, **_k):
    raise RuntimeError("LCM refused the write")


def _obj(guid, **attrs):
    return SimpleNamespace(guid=guid, Guid=guid, ClassName="MoAffixAllomorph", **attrs)


class _Refusing(list):
    Add = staticmethod(_boom)


class _Coll(list):
    # Real membership: R6 verified_add read-backs the owning collection.
    def Add(self, item):
        self.append(item)


def _ctx(**kw):
    env = _obj("item")
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[env]),
        MorphologicalDataOA=SimpleNamespace(
            AdhocCoProhibitionsOC=_Coll()))
    return SimpleNamespace(
        target_handle=SimpleNamespace(Cache=SimpleNamespace(
            LangProject=lang, DefaultAnalWs=1)), **kw)


def _run_phone_env(src, new, dropped):
    owned._reproduce_phone_env_rc(src, new, _ctx(), dropped)


def _run_position(src, new, dropped):
    owned._reproduce_position_rs(src, new, _ctx(), dropped)


def _run_infl_class(src, new, dropped):
    owned._reproduce_inflection_classes_rc(src, new, _ctx(), "tag", {}, dropped)


LEGS = [("PhoneEnvRC", _run_phone_env), ("PositionRS", _run_position),
        ("InflectionClassesRC", _run_infl_class)]


@pytest.mark.parametrize("field,run", LEGS)
@pytest.mark.parametrize("coll", [_Refusing(), None])
def test_failed_link_is_reported(monkeypatch, field, run, coll):
    monkeypatch.setattr(owned, "_resolve_or_create_infl_class",
                        lambda *_a: _obj("item"))
    dropped: list = []
    run(_obj("allo", **{field: [_obj("item")]}), _obj("allo", **{field: coll}), dropped)
    assert [(d.owner_guid, d.field_name, d.item_guid) for d in dropped] == [
        ("allo", field, "item")]
    assert dropped[0].reason.startswith("write failed: ")


def test_failed_msenv_pos_assignment_is_reported(monkeypatch):
    class _Unassignable:
        guid = Guid = "allo"
        MsEnvPartOfSpeechRA = property(lambda self: None, _boom)

    monkeypatch.setattr(owned, "_resolve_or_create_msenv_pos", lambda *_a: _obj("pos"))
    dropped: list = []
    owned._reproduce_msenv_pos_ra(
        _obj("allo", MsEnvPartOfSpeechRA=_obj("pos")), _Unassignable(),
        _ctx(), "tag", {}, dropped)
    assert [(d.field_name, d.item_guid) for d in dropped] == [
        ("MsEnvPartOfSpeechRA", "pos")]


class _RefusingApr:
    guid = Guid = "apr"
    FirstAllomorphRA = property(lambda self: None, _boom)

    def __init__(self):
        self.RestOfAllosRS = _Refusing()
        self.AllomorphsRS = _Refusing()


def test_failed_apr_members_are_each_reported_and_survive_a_second_visit(monkeypatch):
    a, b = _obj("a"), _obj("b")
    src_apr = _obj("apr", FirstAllomorphRA=a, RestOfAllosRS=[b], AllomorphsRS=[a, b])
    creates: list = []

    def _create(_guid):
        creates.append(_guid)
        return _RefusingApr()

    monkeypatch.setattr(owned, "_get_owned_factory",
                        lambda *_a: SimpleNamespace(Create=_create))
    monkeypatch.setattr(owned, "_source_aprs", lambda _s: [src_apr])
    ctx = _ctx(source_handle=None, _copy_set={"a": _obj("a2"), "b": _obj("b2")})
    dropped: list = []
    cache: dict = {}
    for allo in (a, b):  # the APR is reachable from both of its members
        owned._reproduce_aprs_for_allomorph(allo, ctx, "tag", cache, dropped)

    assert len(creates) == 1
    assert [(d.field_name, d.item_guid) for d in dropped] == [
        ("FirstAllomorphRA", "a"), ("RestOfAllosRS", "b"),
        ("AllomorphsRS", "a"), ("AllomorphsRS", "b")]
