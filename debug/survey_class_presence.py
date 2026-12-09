"""Feature 035 (FR-149): regenerate the committed class-presence corpus survey.

READ-ONLY and LCM-free: calls ``debug.fullsweep.coverage.scan_class_presence``
(a byte scan of each ``.fwdata``) over the whole projects root with
``classes=None``, then once per named project. The ``Target[0-9]*`` refusal in
``scan_class_presence`` still applies, and this script additionally refuses a
named project called ``Target`` outright.

Writes deterministic JSON (sorted keys; one ``generated_at`` header) to
``specs/035-fullsweep-fidelity/contracts/class-presence-corpus.json``. A unit
test reads that file, so it travels with the floor.

Usage:
    python debug/survey_class_presence.py [--root DIR] [--out FILE]
    python debug/survey_class_presence.py --check [--root DIR] [--out FILE]

``--check`` writes nothing: it re-scans and compares against the committed
file, ignoring ``generated_at`` (only the counts are normative). Exit 0 when
equal, 1 when they differ (the differing top-level sections are named).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from debug.fullsweep.coverage import scan_class_presence  # noqa: E402

DEFAULT_ROOT = Path(r"C:/ProgramData/SIL/FieldWorks/Projects")
DEFAULT_OUT = (_REPO / "specs" / "035-fullsweep-fidelity" / "contracts"
               / "class-presence-corpus.json")
NAMED_PROJECTS = ("Ejagham Mini", "Mbugwe LizzieHC practice", "Esperanto")
_TARGET = re.compile(r"Target[0-9]*")


def build_survey(root: Path, named=NAMED_PROJECTS) -> dict:
    for name in named:
        if _TARGET.fullmatch(name):
            raise SystemExit("refusing to survey the disposable target %r" % name)
    corpus = scan_class_presence(root, classes=None)
    per_project = {}
    for name in named:
        scan = scan_class_presence(root, classes=None, projects=[name])
        per_project[name] = {
            "missing": scan["missing"],
            "projects_scanned": scan["projects_scanned"],
            "instances": scan["instances"],
        }
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "root": str(root).replace("\\", "/"),
        "corpus": {
            "projects_scanned": corpus["projects_scanned"],
            "skipped": corpus["skipped"],
            "missing": corpus["missing"],
            "instances": corpus["instances"],
            "projects_with": corpus["projects_with"],
        },
        "per_project": per_project,
    }


def diff_surveys(committed: dict, fresh: dict) -> list:
    """Names of the top-level sections that differ, ignoring ``generated_at`` and ``root`` (counts are normative)."""
    keys = (set(committed) | set(fresh)) - {"generated_at", "root"}
    return sorted(k for k in keys if committed.get(k) != fresh.get(k))


def check(root: Path, out: Path) -> int:
    if not out.is_file():
        print("[ERROR] no committed survey at %s" % out)
        return 1
    committed = json.loads(out.read_text(encoding="utf-8"))
    differs = diff_surveys(committed, build_survey(root))
    if differs:
        print("[FAIL] survey differs from %s in: %s" % (out, ", ".join(differs)))
        return 1
    print("[OK] survey counts match %s (generated_at ignored)" % out)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--check", action="store_true",
                    help="compare against the committed file; write nothing")
    args = ap.parse_args(argv)
    if args.check:
        return check(args.root, args.out)
    doc = build_survey(args.root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print("[OK] %d projects, %d classes -> %s" % (
        doc["corpus"]["projects_scanned"], len(doc["corpus"]["instances"]), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
