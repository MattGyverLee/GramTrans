"""Issue #322: PhoneEnvRC / StemNameRA / APR legs need concrete allomorph casts."""

from types import SimpleNamespace

from gramtrans.Lib import owned


class _HiddenOnBase:
    """IMoForm-shaped fake: subclass fields exist only on `_inner`."""

    ClassName = "MoAffixAllomorph"

    def __init__(self, guid, inner):
        self.guid = guid
        self.Guid = guid
        self._inner = inner

    def __getattr__(self, name):
        if name in ("PhoneEnvRC", "StemNameRA", "_inner", "guid", "Guid",
                    "ClassName"):
            raise AttributeError(name)
        return getattr(self._inner, name)


class _AllomorphInner:
    def __init__(self, phone_env_rc=(), stem_name_ra=None):
        self.PhoneEnvRC = list(phone_env_rc)
        self.StemNameRA = stem_name_ra


def _cast(obj):
    return obj._inner if isinstance(obj, _HiddenOnBase) else obj


def _ctx_with_env(env):
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[env]),
        MorphologicalDataOA=SimpleNamespace(
            AdhocCoProhibitionsOC=SimpleNamespace(Add=lambda _o: None)))
    return SimpleNamespace(
        target_handle=SimpleNamespace(Cache=SimpleNamespace(LangProject=lang)),
        source_handle=None,
    )


def test_phone_env_visible_only_after_cast(monkeypatch):
    env = SimpleNamespace(guid="env-1", Guid="env-1")
    src = _HiddenOnBase("allo", _AllomorphInner(phone_env_rc=[env]))
    class _Coll:
        def __init__(self):
            self.items = []

        def Add(self, item):
            self.items.append(item)

    new = SimpleNamespace(guid="allo", PhoneEnvRC=_Coll())
    monkeypatch.setattr(owned, "_cast_allomorph_for_hung_data", _cast)
    dropped: list = []
    owned._reproduce_phone_env_rc(src, new, _ctx_with_env(env), dropped)
    assert not dropped
    assert new.PhoneEnvRC.items == [env]


def test_preview_phone_env_after_cast(monkeypatch):
    env = SimpleNamespace(guid="env-1", Guid="env-1")
    src = _HiddenOnBase("allo", _AllomorphInner(phone_env_rc=[env]))
    monkeypatch.setattr(owned, "_cast_allomorph_for_hung_data", _cast)
    recs = owned._plan_phone_env_rc_decisions(src, _ctx_with_env(env), [])
    assert len(recs) == 1 and recs[0].field_name == "PhoneEnvRC"


def test_apr_members_visible_only_after_cast(monkeypatch):
    member = SimpleNamespace(guid="m1", Guid="m1")
    hidden_apr = SimpleNamespace(FirstAllomorphRA=None)
    visible = SimpleNamespace(
        FirstAllomorphRA=member, RestOfAllosRS=[], AllomorphsRS=[])
    monkeypatch.setattr(owned._categories(), "_cast_rule_concrete",
                        lambda apr: visible if apr is hidden_apr else apr)
    fields = owned._apr_member_fields(hidden_apr)
    assert fields == [("FirstAllomorphRA", member)]