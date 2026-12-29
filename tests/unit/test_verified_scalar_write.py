"""Unit tests for verified scalar writes (R6 extension, #878-#884)."""

from __future__ import annotations

import pytest

from gramtrans.Lib.verified_write import (
    verified_set_string,
    verified_set_string_or_raise,
    verified_setattr,
    verified_setattr_or_raise,
)


class _SilentObj:
    def __init__(self):
        self._val = None

    @property
    def Prop(self):
        return self._val

    @Prop.setter
    def Prop(self, value):
        del value  # silent no-op


class _GuidObj:
    def __init__(self, guid):
        self.guid = guid


def test_setattr_success_and_silent_noop():
    obj = type("O", (), {})()
    ok, detail = verified_setattr(obj, "Prop", 3)
    assert ok and detail == "" and obj.Prop == 3
    ok, detail = verified_setattr(_SilentObj(), "Prop", 3)
    assert not ok and "absent or differs" in detail


def test_setattr_guid_wrapper_and_none_and_bool():
    # Silent holder pre-seeded: read-back wrapper with same GUID.
    silent = _SilentObj()
    silent._val = _GuidObj("abc")
    ok, _ = verified_setattr(silent, "Prop", _GuidObj("ABC"))
    assert ok  # GUID match confirms despite no store
    ok, _ = verified_setattr(silent, "Prop", None)
    assert not ok
    silent._val = 1
    ok, _ = verified_setattr(silent, "Prop", True)
    assert not ok  # bool/int not conflated


def test_setattr_or_raise():
    with pytest.raises(RuntimeError, match="WRITE_FAILED"):
        verified_setattr_or_raise(_SilentObj(), "Prop", "x")


class _SilentMs:
    def set_String(self, ws, value):  # noqa: N802
        pass

    def get_String(self, ws):  # noqa: N802
        return None


class _StoringMs:
    def __init__(self):
        self.calls = []

    def set_String(self, ws, value):  # noqa: N802
        self.calls.append((ws, value))

    def get_String(self, ws):  # noqa: N802
        for w, v in reversed(self.calls):
            if w == ws:
                return v
        return None


class _TsString:
    def __init__(self, text):
        self.Text = text


def test_set_string_silent_and_storing_and_tss():
    ok, detail = verified_set_string(_SilentMs(), 1, "hello")
    assert not ok and "absent or differs" in detail
    ms = _StoringMs()
    ok, _ = verified_set_string(ms, 1, _TsString("hello"), text="hello")
    assert ok
    with pytest.raises(RuntimeError, match="WRITE_FAILED"):
        verified_set_string_or_raise(_SilentMs(), 1, "hello")
