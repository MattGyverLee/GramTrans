"""Issue #406 — MsEnvFeaturesOA drops reach extra_skips when dropped is unwired."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Allo:
    guid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


class _Fs:
    guid = "ffffffff-1111-2222-3333-444444444444"


def test_msenv_field_drop_sinks_to_exec_skips_when_dropped_unwired():
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.AFFIXES,
    )
    allo = _Allo()
    fs = _Fs()
    owned._drop_msenv_field(
        None, allo.guid, "test-allo", fs,
        "target feature-structure factory not obtainable", ctx=ctx)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIXES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == allo.guid
    assert "MsEnvFeaturesOA" in sk.detail
    assert "factory not obtainable" in sk.detail


def test_msenv_field_drop_still_uses_dropped_list_when_wired():
    dropped = []
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    allo = _Allo()
    fs = _Fs()
    owned._drop_msenv_field(
        dropped, allo.guid, "test-allo", fs,
        "specs unreadable", ctx=ctx)
    assert len(dropped) == 1
    assert dropped[0].field_name == "MsEnvFeaturesOA"
    assert len(exec_skips) == 0