"""Issue #963: matcher natural-key subclass guard must read ClassName on live proxies."""
import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import matcher
from gramtrans.Lib import texts as texts_mod


class _HiddenStaticClassName:
    """Live LCM shape: static wrapper hides ``ClassName`` on the uncast object."""


def test_class_name_reads_via_icm_object(monkeypatch):
    captured = []

    class _FakeICmObject:
        def __init__(self, obj):
            captured.append(obj)

        @property
        def ClassName(self):
            return "PhNCFeatures"

    sil = types.ModuleType("SIL.LCModel")
    sil.ICmObject = _FakeICmObject
    monkeypatch.setitem(sys.modules, "SIL.LCModel", sil)

    obj = _HiddenStaticClassName()
    assert matcher._class_name(obj) == "PhNCFeatures"
    assert captured == [obj]


def test_natural_key_eligibility_subclass_mismatch_via_icm(monkeypatch):
    class _FakeICmObject:
        def __init__(self, _obj):
            pass

        @property
        def ClassName(self):
            return "PhNCFeatures"

    sil = types.ModuleType("SIL.LCModel")
    sil.ICmObject = _FakeICmObject
    monkeypatch.setitem(sys.modules, "SIL.LCModel", sil)

    wrong = _HiddenStaticClassName()
    assert matcher.natural_key_eligibility("PhNCSegments", wrong) == (
        matcher.KEY_INELIGIBLE_SUBCLASS_MISMATCH
    )


def test_natural_key_eligibility_fake_without_classname_still_eligible(monkeypatch):
    def _not_dotnet(_obj):
        return False

    monkeypatch.setattr(texts_mod, "_is_dotnet_object", _not_dotnet)
    fake = SimpleNamespace(Name=SimpleNamespace())
    assert matcher.natural_key_eligibility("PhNCSegments", fake) == ""


def test_natural_key_eligibility_unreadable_live_subclass_restricted(monkeypatch):
    def _live(_obj):
        return True

    monkeypatch.setattr(texts_mod, "_is_dotnet_object", _live)

    class _BrokenICm:
        def __init__(self, _obj):
            raise RuntimeError("ClassName unreadable")

    sil = types.ModuleType("SIL.LCModel")
    sil.ICmObject = _BrokenICm
    monkeypatch.setitem(sys.modules, "SIL.LCModel", sil)

    live = _HiddenStaticClassName()
    assert matcher.natural_key_eligibility("PhNCSegments", live) == (
        matcher.KEY_INELIGIBLE_SUBCLASS_MISMATCH
    )