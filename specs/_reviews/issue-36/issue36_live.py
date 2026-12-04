import sys, pathlib
sys.path.insert(0, 'tests')
from integration.harness import full_run as fr, restore
from gramtrans.Lib.models import GrammarCategory as GC
SRC = "Mbugwe Lizzie"; TGT = "Target"
TPATH = r"C:\ProgramData\SIL\FieldWorks\Projects\Target"
POS = "923e5aed-d84a-48b0-9b7a-331c1336864a"; SN = "c1724868-9eeb-4e32-a5f7-f01e752d5260"
def find(proj):
    from SIL.LCModel import IPartOfSpeech
    from System import Guid
    res = {"pos": False, "sn_in_pos": False, "sn_anywhere": False}
    def walk(pos):
        pos = IPartOfSpeech(pos)
        if str(pos.Guid) == POS: res["pos"] = True
        for sn in pos.StemNamesOC:
            if str(sn.Guid) == SN:
                res["sn_anywhere"] = True
                if str(pos.Guid) == POS: res["sn_in_pos"] = True
        for s in pos.SubPossibilitiesOS: walk(s)
    for p in proj.lp.PartsOfSpeechOA.PossibilitiesOS: walk(p)
    return res
def read(tag):
    with fr.source_readonly(TGT) as p: print("[%s]" % tag, find(p))
def counts(proj):
    from SIL.LCModel import IPartOfSpeech
    r = {}
    def walk(pos):
        pos = IPartOfSpeech(pos)
        if str(pos.Guid) == POS:
            r["inflectable"] = sorted(str(x.Guid) for x in pos.InflectableFeatsRC)
            r["exception"] = sorted(str(x.Guid) for x in pos.ReferenceFormsOC) if False else None
        for s in pos.SubPossibilitiesOS: walk(s)
    for p in proj.lp.PartsOfSpeechOA.PossibilitiesOS: walk(p)
    return r
mode = sys.argv[1]
if mode == "counts":
    with fr.source_readonly(sys.argv[2]) as p: print("[COUNTS %s]" % sys.argv[2], counts(p))
    sys.exit(0)
if mode == "restore":
    restore.restore_target(TGT, "backups/Target 2026-07-06 0218.fwbackup")
elif mode == "before": read("BEFORE")
elif mode == "after": read("AFTER")
elif mode == "run":
    keep = {GC.STEM_NAMES} | ({GC.GRAM_CATEGORIES} if len(sys.argv) > 2 and sys.argv[2] == "r1" else set())
    if len(sys.argv) > 2 and sys.argv[2] == "r3":
        keep = {c for c in GC if c.name in ("GRAM_CATEGORIES","POS_INFLECTABLE_FEATS","EXCEPTION_FEATURES","INFLECTION_FEATURES","FEATURE_STRUCT_TYPES")}
    excl = frozenset(c for c in GC if c not in keep)
    plan, rep = fr.run_full_transfer(SRC, TGT, TPATH, exclude=excl)
    print("[PLAN] actions in order:")
    for i, a in enumerate(plan.actions):
        print("[PLAN] %d %s %s %s" % (i, getattr(a.category, "value", a.category), a.source_guid, getattr(a, "name", "")))
    print("[PLAN] skips:", [(getattr(s.category, "value", s.category), s.source_guid) for s in plan.skips])
    print("[REPORT]", rep.to_snapshot_json()[:1500])
