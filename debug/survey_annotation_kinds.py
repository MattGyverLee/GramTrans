"""Issue #312: corpus owner/type classification of CmBaseAnnotations.

READ-ONLY and LCM-free: parses each project's ``.fwdata`` as XML (never
opens a project through LCM, never takes a lock, never writes), extracts
every ``CmBaseAnnotation`` row's owner class, ``BeginObjectRA`` class and
``AnnotationTypeRA`` type name, and classifies each instance with
``Lib/annotations.py``'s one rule. ``CmIndirectAnnotation`` instances are
counted per project and reported, never classified into a disposition
(classify-and-report only stands, #312).

This is the evidence run the #312 acceptance asks for ("owner/type
classification of corpus annotations recorded as evidence"). It needs a
corpus host -- a projects root holding real ``.fwdata`` files. The
implementation VM has none, so there the run is a named remainder; the
synthetic-fixture tests prove the scanner + report format offline.

Usage (corpus host, from the repo root):

    python debug/survey_annotation_kinds.py \
        --root "C:/ProgramData/SIL/FieldWorks/Projects" \
        --out-json specs/035-fullsweep-fidelity/contracts/annotation-kind-census.json \
        --out-md   specs/035-fullsweep-fidelity/contracts/annotation-kind-census.md

``Target[0-9]*`` projects are refused as evidence (the disposable target
pool's contents are the harness's own writes), matching
``coverage.scan_class_presence``. A project whose ``.fwdata`` cannot be
parsed is recorded in ``errors`` and the exit code is 1 -- a silently
skipped project would understate the census exactly where it matters.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
for _p in (_REPO, _REPO / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from gramtrans.Lib.annotations import (  # noqa: E402
    corpus_evidence_report,
    format_corpus_evidence_markdown,
)

DEFAULT_ROOT = Path(r"C:/ProgramData/SIL/FieldWorks/Projects")
_TARGET = re.compile(r"Target[0-9]*")

#: Owning fields an annotation hangs in. Owner class is resolved ONLY
#: through these: any other field referencing an annotation is a
#: reference, not ownership, and guessing from it would misclassify.
_OWNING_FIELDS = ("AnnotationsOC", "ResponsesOS")


def parse_fwdata_annotations(fwdata: Path) -> tuple:
    """``(annotation rows, indirect count)`` from one ``.fwdata`` file.

    Rows carry ``guid`` / ``owner_class`` / ``begin_class`` /
    ``begin_guid`` / ``type_name`` -- the ``classify_annotation_rows``
    input shape. Streaming parse: a corpus ``.fwdata`` can be hundreds
    of MB, and only annotation/defn/owner facts are retained.
    """
    guid_class: dict = {}
    defn_names: dict = {}
    annotations: dict = {}
    indirect = 0
    owners: dict = {}  # annotation guid -> owner guid

    for _event, elem in ET.iterparse(str(fwdata), events=("end",)):
        if elem.tag != "rt":
            continue
        cls = elem.get("class") or ""
        guid = (elem.get("guid") or "").lower()
        if guid and cls:
            guid_class[guid] = cls
        if cls == "CmIndirectAnnotation":
            indirect += 1
        elif cls == "CmAnnotationDefn" and guid:
            name = ""
            name_elem = elem.find("Name")
            if name_elem is not None:
                for alt in name_elem:
                    if alt.text and alt.text.strip():
                        name = alt.text.strip()
                        break
            if name:
                defn_names[guid] = name
        elif cls == "CmBaseAnnotation" and guid:
            row = {"guid": guid, "begin_guid": "", "type_guid": ""}
            for field in ("BeginObjectRA", "AnnotationTypeRA"):
                ref = elem.find("%s/objsur" % field)
                if ref is not None:
                    key = "begin_guid" if field == "BeginObjectRA" else "type_guid"
                    row[key] = (ref.get("guid") or "").lower()
            annotations[guid] = row
        # Ownership: this row may OWN annotations (LangProject /
        # ScrBookAnnotations). Recorded for every row, resolved after
        # the pass when every guid's class is known.
        if guid:
            for field in _OWNING_FIELDS:
                container = elem.find(field)
                if container is None:
                    continue
                for ref in container.findall("objsur"):
                    owned = (ref.get("guid") or "").lower()
                    if owned:
                        owners[owned] = guid
        elem.clear()

    rows = []
    for guid in sorted(annotations):
        row = annotations[guid]
        owner_guid = owners.get(guid, "")
        rows.append({
            "guid": guid,
            "owner_class": guid_class.get(owner_guid, ""),
            "begin_class": guid_class.get(row["begin_guid"], ""),
            "begin_guid": row["begin_guid"],
            "type_name": defn_names.get(row["type_guid"], ""),
        })
    return rows, indirect


def survey_projects(root: Path, projects=None) -> tuple:
    """``(report, errors)`` over a projects root (``<root>/<project>/*.fwdata``)."""
    root = Path(root)
    only = set(projects) if projects else None
    per_project: dict = {}
    indirect_counts: dict = {}
    errors: list = []
    for fwdata in sorted(root.glob("*/*.fwdata")):
        project = fwdata.parent.name
        if _TARGET.fullmatch(project):
            continue
        if only is not None and project not in only:
            continue
        try:
            rows, indirect = parse_fwdata_annotations(fwdata)
        except Exception as exc:  # noqa: BLE001 -- recorded, exit 1
            errors.append({"project": project,
                           "error": "%s: %s" % (type(exc).__name__, exc)})
            continue
        per_project[project] = rows
        indirect_counts[project] = indirect
    if only:
        for project in sorted(only - set(per_project)
                              - {e["project"] for e in errors}):
            errors.append({"project": project,
                           "error": "project not found under %s" % root})
    report = corpus_evidence_report(
        per_project, indirect_counts=indirect_counts)
    report["root"] = str(root).replace("\\", "/")
    report["errors"] = errors
    return report, errors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(DEFAULT_ROOT),
                        help="FieldWorks projects root")
    parser.add_argument("--project", action="append", dest="projects",
                        help="survey only this project (repeatable)")
    parser.add_argument("--out-json", help="write the JSON evidence here")
    parser.add_argument("--out-md", help="write the markdown evidence here")
    args = parser.parse_args(argv)

    report, errors = survey_projects(Path(args.root), args.projects)
    markdown = format_corpus_evidence_markdown(report)
    if args.out_json:
        Path(args.out_json).write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
    if args.out_md:
        Path(args.out_md).write_text(markdown, encoding="utf-8")
    print(markdown, end="")
    for error in errors:
        print("[ERROR] %s: %s" % (error["project"], error["error"]),
              file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
