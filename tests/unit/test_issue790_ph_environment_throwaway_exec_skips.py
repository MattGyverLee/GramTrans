"""Issue #790: throwaway dropped=[] must not hide ph_environment reporter losses."""

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_ph_environment_drop_throwaway_list_uses_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    env_guid = "Env-Guid-1"

    categories._report_ph_environment_drop(
        [],
        env_guid=env_guid,
        field_name="SyncableProperties",
        item_name=env_guid,
        reason="Environments sync failed: TypeError: boom",
        ctx=ctx,
    )

    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.PH_ENVIRONMENT
    assert skip.source_guid == env_guid.lower()
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "boom" in skip.detail