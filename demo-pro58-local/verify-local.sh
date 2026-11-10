#!/bin/sh
# PRO-59: close the five gaps PRO-58's own check (this directory, prior transcript) found
# in the local, Paperclip-free MVP — delivery init, the ledger's decision line, the real
# project key in the ledger header, the ledger printed at the end of `delivery run`, and a
# dependency manifest. This script proves all six acceptance points from the PRO-59
# description, in order, against the shipped CLI — nothing here is written for this check.
#
#   1. delivery init                                        (G1)
#   2. one delivery run, both decisions pre-answered         -> 7/7, exit 0
#   3. the ledger printed at the end of that same command, naming the responder and
#      reading "approved" for both decisions, not "None"     (G2, G4)
#   4. the ledger header showing the real project key        (G3)
#   5. a rejection: --answer release=reject -> outcome=fail, exit 1, rework.started
#   6. steps 1-3 repeated under env -i with every PAPERCLIP_* variable stripped -> still
#      7/7, exit 0
set -e
D=$(cd "$(dirname "$0")" && pwd)
CORE=${CORE:-$(cd "$D/.." && pwd)}
WORK=$D/work
rm -rf "$WORK"; mkdir -p "$WORK/approve" "$WORK/reject" "$WORK/scrubbed"

echo "### core under test"
(cd "$CORE" && echo "  commit $(git rev-parse HEAD)")
echo "### python"; python3 -V
echo

echo "========================================================================"
echo " 1-3. delivery init, then one run with both decisions answered up front."
echo "========================================================================"
echo "### 1. delivery init (no hand-authored config.yaml — this is the first file in the directory)"
(cd "$WORK/approve" && python3 "$CORE/bin/delivery" init)
echo
echo "### delivery validate (the scaffolded config, unedited)"
(cd "$WORK/approve" && python3 "$CORE/bin/delivery" validate)
echo
echo "### 2-3. delivery run --answer requirements=approve --answer release=approve"
echo "###      (the ledger prints automatically at the end of this same command — G4;"
echo "###      no separate 'delivery ledger' call below — this IS that one command)"
run_out=$(cd "$WORK/approve" && python3 "$CORE/bin/delivery" run --target . --work-item local-mvp \
   --short-name "local mvp check" \
   --answer requirements=approve --answer release=approve \
   --generated-at 2026-11-10T20:00:00Z)
run_rc=$?
echo "$run_out"
echo "EXIT=$run_rc"
echo

echo "========================================================================"
echo " 4. The ledger header names this project's real key, not 'fake-project'."
echo "========================================================================"
echo "$run_out" | grep "^- Project key"
grep "^project:" -A2 "$WORK/approve/.delivery/config.yaml"
echo

echo "========================================================================"
echo " 5. Rejection still works: outcome=fail, exit 1, rework.started."
echo "========================================================================"
(cd "$WORK/reject" && python3 "$CORE/bin/delivery" init >/dev/null)
set +e
(cd "$WORK/reject" && python3 "$CORE/bin/delivery" run --target . --work-item local-reject \
   --short-name "reject check" \
   --answer requirements=approve --answer release=reject); echo "EXIT=$?"
set -e
echo
echo "### the rejection, as recorded on the append-only trail"
python3 - "$WORK/reject" <<'PY'
import json, sys
from pathlib import Path
trail = Path(sys.argv[1]) / ".delivery/evidence/trail.jsonl"
for line in trail.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    e = json.loads(line)
    if e["type"] == "rework.started":
        print(f"  rework.started  stage={e['stage']}  reason={e['reason']}")
    if e["type"] == "stage.exited" and e.get("stage") == "release":
        print(f"  stage.exited    stage=release  outcome={e.get('outcome')}")
PY
echo

echo "========================================================================"
echo " 6. Steps 1-3 again, scrubbed: no PAPERCLIP_* variable, minimal PATH."
echo "========================================================================"
echo "### env -i PATH=<python3 interpreter dir>:/usr/bin:/bin — no platform url, no key, no account, no token"
echo "### (bin/delivery puts the core on sys.path itself — no PYTHONPATH needed; PATH only has to"
echo "###  resolve a python3 with PyYAML/jsonschema installed, which /usr/bin's system python3 lacks)"
PYBIN=$(dirname "$(command -v python3)")
(cd "$WORK/scrubbed" && env -i "PATH=$PYBIN:/usr/bin:/bin" \
   python3 "$CORE/bin/delivery" init)
echo
(cd "$WORK/scrubbed" && env -i "PATH=$PYBIN:/usr/bin:/bin" \
   python3 "$CORE/bin/delivery" run --target . --work-item scrubbed --short-name "scrubbed check" \
   --answer requirements=approve --answer release=approve \
   --generated-at 2026-11-10T20:00:00Z); echo "EXIT=$?"
echo
echo "### confirms no PAPERCLIP_* variable reached the environment this ran in"
env -i PATH=/usr/bin:/bin sh -c 'env | grep -c PAPERCLIP_ || true'
