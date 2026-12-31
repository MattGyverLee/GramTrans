"""Issue #953: _resolve_by_guid must not bypass expect_class on unreadable ClassName."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms


class _Obj:
    def __init__(self, guid, class_name="WfiAnalysis"):
        self.guid = guid
        self.Guid = guid
        self.ClassName = class_name


class _Target:
    def __init__(self, registry):
        self._registry = registry

    def get_object_by_guid(self, guid):
        return self._registry.get(guid)


def test_wrong_class_still_rejected():
    target = _Target({"g": _Obj("g", "WfiWordform")})
    assert wordforms._resolve_by_guid(
        target, "g", expect_class="WfiAnalysis") is None


def test_offline_fake_without_classname_still_accepted():
    target = _Target({"g": SimpleNamespace(guid="g")})
    assert wordforms._resolve_by_guid(
        target, "g", expect_class="WfiAnalysis") is not None


def test_classname_read_failure_not_accepted_as_match():
    class _BadClassName:
        guid = "g"
        Guid = "g"

        @property
        def ClassName(self):
            raise RuntimeError("ClassName refused")

    target = _Target({"g": _BadClassName()})
    assert wordforms._resolve_by_guid(
        target, "g", expect_class="WfiAnalysis") is None


def test_non_str_classname_on_live_object_not_accepted(monkeypatch):
    obj = SimpleNamespace(guid="g", Guid="g", ClassName=42)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)
    target = _Target({"g": obj})
    assert wordforms._resolve_by_guid(
        target, "g", expect_class="WfiAnalysis") is None