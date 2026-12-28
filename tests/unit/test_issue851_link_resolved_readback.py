"""Issue #851: owned._link_resolved_item read-backs collection Add (#132)."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import SkipReason


def _obj(guid, **attrs):
    return SimpleNamespace(guid=guid, Guid=guid, ClassName="MoAffixAllomorph", **attrs)


class _Seq(list):
    def Add(self, x):
        self.append(x)


class _NoOpAddSeq(_Seq):
    """Add does nothing — simulates a silent LCM no-op."""

    def Add(self, x):
        pass


def _ctx(**kw):
    env = _obj("env")
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[env]))
    return SimpleNamespace(
        target_handle=SimpleNamespace(Cache=SimpleNamespace(
            LangProject=lang, DefaultAnalWs=1)),
        **kw)


def test_phone_env_silent_add_no_op_reported():
    dropped: list = []
    owned._reproduce_phone_env_rc(
        _obj("allo", PhoneEnvRC=[_obj("env")]),
        _obj("allo", PhoneEnvRC=_NoOpAddSeq()),
        _ctx(),
        dropped,
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "PhoneEnvRC"
    assert "WRITE_FAILED" in dropped[0].reason


def test_phone_env_silent_add_reaches_exec_skips():
    exec_skips: list = []
    owned._reproduce_phone_env_rc(
        _obj("allo", PhoneEnvRC=[_obj("env")]),
        _obj("allo", PhoneEnvRC=_NoOpAddSeq()),
        _ctx(_exec_skips=exec_skips, _closure_category=None),
        None,
    )
    assert len(exec_skips) == 1
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in exec_skips[0].detail


def test_phone_env_success_still_links():
    dropped: list = []
    env = _obj("env")
    new = _obj("allo", PhoneEnvRC=_Seq())
    owned._reproduce_phone_env_rc(
        _obj("allo", PhoneEnvRC=[env]),
        new,
        _ctx(),
        dropped,
    )
    assert list(new.PhoneEnvRC) == [env]
    assert not dropped