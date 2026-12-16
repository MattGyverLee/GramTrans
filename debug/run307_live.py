"""Issues #307 / #317 live check (attended, DESTRUCTIVE: restores and writes Target).

Restores Target, transfers the inflection features first (so the MsEnv feature
value resolves), then transfers affixes with a fault injected into the
MsEnvFeaturesOA write, and checks the drop records Preview and Move produce.

PREREQ: the Ejagham028Src fixture populated by `debug/build028_fixture.py --write`.

NOTE (#317): flexicon writes MsEnvFeaturesOA before the leg under test runs, and
the leg then has nothing to do. The three fault modes therefore switch flexicon's
write off in-process. Mode `ok` runs the shipped code unmodified and is the #317
acceptance run.

Run one mode at a time:
    set GRAMTRANS_E2E=1 && python debug/run307_live.py MODE

    unavailable  factories unobtainable  -> same field drop in Preview and Move
    create       structure create fails  -> Preview clean, Move field drop
    spec         feature-value create fails -> Preview clean, Move spec drop
    ok           no fault                -> no drop, field populated, structure
                                            keeps its source GUID
"""
from __future__ import annotations

import os
import sys

import run028_live as base  # also puts src/ and tests/integration on sys.path

MODES = ("unavailable", "create", "spec", "ok")


def _struct_guids(name):
    """Read-only: {allomorph guid: (MsEnvFeaturesOA guid, {spec guids})}."""
    from flexicon import FLExProject
    from SIL.LCModel import ILexEntry, IMoAffixAllomorph
    proj = FLExProject()
    proj.OpenProject(projectName=name, writeEnabled=False)
    try:
        out = {}
        for e in map(ILexEntry, proj.LexEntry.GetAll()):
            for allo in [e.LexemeFormOA] + list(e.AlternateFormsOS):
                if allo is None or allo.ClassName != "MoAffixAllomorph":
                    continue
                fs = IMoAffixAllomorph(allo).MsEnvFeaturesOA
                if fs is not None:
                    out[str(allo.Guid)] = (
                        str(fs.Guid), {str(sp.Guid) for sp in fs.FeatureSpecsOC})
        return out
    finally:
        proj.CloseProject()


class _Boom:
    def Create(self, *_args):
        raise RuntimeError("#307 injected create failure")


def _drops(obj):
    return [(d.owner_guid, d.item_guid, d.reason) for d in obj.dropped_items
            if d.field_name == "MsEnvFeaturesOA"]


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode not in MODES or os.environ.get("GRAMTRANS_E2E") != "1":
        print(__doc__)
        return 3
    from gramtrans.Lib import categories, models, owned
    from harness import restore

    if not base.diagnose("SOURCE", base.SOURCE)["MsEnvFeaturesOA"]:
        print("[ERROR] source fixture has no MsEnvFeaturesOA")
        return 2
    restore.restore_target(base.TARGET, backup_path=str(base.BACKUP))

    # Pass 1: features only. run_transfer() imports Selection at call time.
    real_selection = models.Selection
    models.Selection = lambda categories: real_selection(
        categories={models.GrammarCategory.INFLECTION_FEATURES: True})
    try:
        base.run_transfer()
    finally:
        models.Selection = real_selection
    pre = base.diagnose("after features-only Move")["MsEnvFeaturesOA"]

    # Pass 2: affixes, with the fault injected.
    real_apply = categories._apply_msenv_struct
    if mode != "ok":
        categories._apply_msenv_struct = lambda *_args: None
    real = owned._msenv_feature_factories
    owned._msenv_feature_factories = {
        "unavailable": lambda t: None,
        "create": lambda t: (_Boom(), real(t)[1]),
        "spec": lambda t: (real(t)[0], _Boom()),
        "ok": real,
    }[mode]
    try:
        plan, report = base.run_transfer()
    finally:
        owned._msenv_feature_factories = real
        categories._apply_msenv_struct = real_apply
    post = base.diagnose("after affix Move")["MsEnvFeaturesOA"]

    preview, move = _drops(plan), _drops(report)
    print("[307] mode=%s populated %d -> %d\n  preview=%s\n  move=%s"
          % (mode, pre, post, preview, move))
    expected = {
        "unavailable": owned._MSENV_FEATSTRUC_UNCREATABLE_REASON,
        "create": owned._MSENV_FEATSTRUC_WRITE_FAILED_REASON,
        "spec": owned._MSENV_FEATSPEC_WRITE_FAILED_REASON,
    }.get(mode)
    if mode == "ok":
        src_guids, tgt_guids = _struct_guids(base.SOURCE), _struct_guids(base.TARGET)
        none = (None, set())
        kept = all(tgt_guids.get(a, none)[0] == g[0] for a, g in src_guids.items())
        print("  structure GUIDs kept: %s (%d source)" % (kept, len(src_guids)))
        # Informational, not part of PASS: flexicon mints new spec GUIDs.
        print("  spec GUIDs kept: %s" % all(
            tgt_guids.get(a, none)[1] == g[1] for a, g in src_guids.items()))
        ok = not preview and not move and post > pre and kept
    else:
        ok = (bool(move) and {r for _, _, r in move} == {expected}
              and preview == (move if mode == "unavailable" else []))
    print("[%s] issue #307/#317 live check: %s" % ("PASS" if ok else "FAIL", mode))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
