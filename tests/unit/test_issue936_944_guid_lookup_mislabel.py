"""Class-wide (#936-#944): GUID lookup failure != absent/not-copied.

flexicon ``Object(guid)`` raises FP_ParameterError for a genuinely
absent GUID; any other raise is a host read failure and must report
(or raise / skip-create), never mislabel as absent.
"""
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, transfer, virtual_ordering, wordforms


class FP_ParameterError(Exception):
    pass


def _raiser(exc):
    return lambda _g: (_ for _ in ()).throw(exc)


def test_wordforms_absent_guid_is_none_not_read_failure():
    ctx = SimpleNamespace(_exec_skips=[])
    target = SimpleNamespace(Object=_raiser(FP_ParameterError("no such")))
    assert wordforms._target_object_by_guid(
        target, "g-1", dropped=None, ctx=ctx) is None
    assert ctx._exec_skips == []


def test_categories_absent_guid_is_none_not_read_failure():
    target = SimpleNamespace(Object=_raiser(FP_ParameterError("no such")))
    assert categories._target_object_by_guid(target, "g-1") is None


def test_resolve_guid_absent_none_read_failure_raises():
    absent = SimpleNamespace(Object=_raiser(FP_ParameterError("no such")))
    assert transfer._resolve_guid_in_target(absent, "g-1") is None
    broken = SimpleNamespace(Object=_raiser(OSError("host down")))
    with pytest.raises(transfer.PlannedDestinationError):
        transfer._resolve_guid_in_target(broken, "g-1")


def test_idempotency_guard_read_failure_skips_create():
    warnings = []
    sink = SimpleNamespace(Warning=warnings.append)
    broken = SimpleNamespace(Object=_raiser(OSError("host down")))
    found, obj = transfer._idempotency_guard(
        broken, "abcdef12-3456", "LexEntry", sink)
    assert (found, obj) == (True, None)
    assert warnings and "could not be read" in warnings[0]
    absent = SimpleNamespace(Object=_raiser(FP_ParameterError("no such")))
    assert transfer._idempotency_guard(
        absent, "abcdef12-3456", "LexEntry", sink) == (False, None)


def test_virtual_ordering_read_failure_reported_not_absent():
    errors = []
    broken = SimpleNamespace(Object=_raiser(OSError("host down")))
    found = virtual_ordering._target_object(
        broken, "g-1", on_error=lambda g, e: errors.append((g, e)))
    assert found is virtual_ordering._TARGET_READ_FAILED
    assert len(errors) == 1
    absent = SimpleNamespace(Object=_raiser(FP_ParameterError("no such")))
    assert virtual_ordering._target_object(
        absent, "g-1", on_error=lambda g, e: errors.append((g, e))) is None
    assert len(errors) == 1
