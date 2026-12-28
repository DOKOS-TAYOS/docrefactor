#!/usr/bin/env bash
# Synthetic-only patch version comparison; never change the checked-out product.
set -euo pipefail
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/candidate/research/pdf" "$scratch/candidate/src"
cp research/pdf/{run.sh,Dockerfile,experiment.py,holdout.py,requirements.txt} \
  "$scratch/candidate/research/pdf/"
cp -r src/docrefactor "$scratch/candidate/src/"
python - "$scratch/candidate" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
replacements = {
    "research/pdf/experiment.py": ('PIN = "7.2.0"', 'PIN = "7.4.2"'),
    "src/docrefactor/extraction.py": ('if version != "7.2.0":', 'if version != "7.4.2":'),
    "src/docrefactor/format_worker.py": ('if pypdf.__version__ != "7.2.0":',
                                        'if pypdf.__version__ != "7.4.2":'),
}
for name, (old, new) in replacements.items():
    path = root / name
    raw = path.read_bytes()
    if raw.count(old.encode()) != 1:
        raise RuntimeError("unexpected_patch_context:" + name)
    path.write_bytes(raw.replace(old.encode(), new.encode()))
requirements = root / "research/pdf/requirements.txt"
if b"pypdf==7.2.0 " not in requirements.read_bytes():
    raise RuntimeError("unexpected_baseline_pin")
requirements.write_text(
    "# Isolated patch candidate; not an admitted production profile.\n"
    "# https://pypi.org/project/pypdf/7.4.2/#files\n"
    "pypdf==7.4.2 --hash=sha256:50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7\n",
    encoding="utf-8",
)
PY
# Both use the established hash-lock, offline nonroot runtime, and fixture sets.
bash research/pdf/run.sh | tee "$scratch/baseline.log"
(cd "$scratch/candidate" && bash research/pdf/run.sh) | tee "$scratch/candidate.log"
python - "$scratch" <<'PY'
from pathlib import Path
import json
import re
import sys

root = Path(sys.argv[1])

def read_report(name: str) -> dict:
    reports = []
    for line in (root / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("{"):
            item = json.loads(line)
            if isinstance(item, dict) and item.get("synthetic_only") is True and "a3b_frozen_holdout" in item:
                reports.append(item)
    if len(reports) != 1:
        raise RuntimeError("expected_one_synthetic_report:" + name)
    return reports[0]

def row_map(report: dict, rows: str, expected: int) -> dict:
    result = {}
    for row in report[rows]:
        item = {key: value for key, value in row.items() if key != "seconds"}
        # Generated encrypted bytes need not be identical between independent runs.
        if item["name"] == "pdf-encrypted-generated":
            item.pop("sha256")
        if item["name"] in result:
            raise RuntimeError("duplicate_fixture:" + item["name"])
        result[item["name"]] = item
    if len(result) != expected:
        raise RuntimeError("unexpected_fixture_count:" + rows)
    return result

def base_identity(name: str) -> str:
    matches = [line for line in (root / name).read_text(encoding="utf-8").splitlines()
               if re.fullmatch(r"sha256:[0-9a-f]{64} \[.*\]", line)]
    if len(matches) != 1:
        raise RuntimeError("expected_one_recorded_base:" + name)
    return matches[0]

old = read_report("baseline.log")
new = read_report("candidate.log")
if base_identity("baseline.log") != base_identity("candidate.log") or old["python"] != new["python"]:
    raise RuntimeError("research_base_changed")
for report, version in ((old, "7.2.0"), (new, "7.4.2")):
    if (report["package"]["version"] != version
            or report["candidate_adopted"] is not False
            or report["complete_coverage"] is not False
            or report["clearance_authorized"] is not False
            or report["model_calls"] != 0
            or report["a3b_frozen_holdout"]["baseline_invariants_verified"] is not True):
        raise RuntimeError("unexpected_research_profile:" + version)

differences = []
comparisons = 0
for scope, a, b, count in (
    ("historical", old, new, 10),
    ("frozen", old["a3b_frozen_holdout"], new["a3b_frozen_holdout"], 24),
):
    for rows in ("baseline", "candidate"):
        left = row_map(a, rows, count)
        right = row_map(b, rows, count)
        comparisons += count
        if left.keys() != right.keys():
            raise RuntimeError("fixture_set_changed:" + scope + ":" + rows)
        for name in sorted(left):
            changed = sorted(key for key in left[name].keys() | right[name].keys()
                             if key not in left[name] or key not in right[name]
                             or left[name][key] != right[name][key])
            if changed:
                differences.append({"scope": scope, "rows": rows, "fixture": name,
                                    "changed_fields": changed})

metadata_changes = sorted(key for key in ("requires", "license")
                          if old["package"].get(key) != new["package"].get(key))
print(json.dumps({"synthetic_only": True, "old_version": "7.2.0", "new_version": "7.4.2",
                  "row_comparisons": comparisons, "differences": differences,
                  "dependency_metadata_changes": metadata_changes,
                  "candidate_adopted": False, "recovery_compatibility_verified": False},
                 sort_keys=True))
if differences or metadata_changes:
    raise RuntimeError("patch_candidate_requires_review")
PY
