"""Issue #951: _class_matches must not bypass expected_class on live objects
when ClassName is unreadable."""
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories


class _BrokenClassName:
    @property
    def ClassName(self):
        raise OSError("host read failure")


def test_class_matches_read_failure_is_non_match():
    assert not categories._class_matches(_BrokenClassName(), "FsClosedFeature")


def test_class_matches_live_none_classname_is_non_match(monkeypatch):
    live = SimpleNamespace(ClassName=None)

    def _live_dotnet(_obj):
        return True

    monkeypatch.setattr(categories, "_is_dotnet", _live_dotnet)
    assert not categories._class_matches(live, "FsClosedFeature")


def test_class_matches_fake_without_classname_still_passes(monkeypatch):
    fake = SimpleNamespace()

    def _not_dotnet(_obj):
        return False

    monkeypatch.setattr(categories, "_is_dotnet", _not_dotnet)
    assert categories._class_matches(fake, "FsClosedFeature")


def test_class_matches_normal_match_and_mismatch():
    assert categories._class_matches(
        SimpleNamespace(ClassName="FsClosedFeature"), "FsClosedFeature")
    assert not categories._class_matches(
        SimpleNamespace(ClassName="LexEntry"), "FsClosedFeature")


def test_resolve_target_by_guid_read_failure_not_used_with_expected_class():
    target = SimpleNamespace(
        get_object_by_guid=lambda _g: _BrokenClassName())
    assert categories._resolve_target_by_guid(
        target, "g-1", expected_class="FsClosedFeature") is None