#!/bin/sh
# PRO-59: close the gaps PRO-58's own check (this directory, prior transcript) found in the
# local, Paperclip-free MVP, plus the board's four amendment conditions (A1-A4) added after
# the original acceptance list. This script proves, in order, against the shipped CLI:
#
#   A1. a CLEAN INSTALL: a fresh, empty virtualenv, `pip install -r requirements.txt`, and
#       everything below run from inside it — nothing preinstalled assumed.
#    1. delivery init                                                            (G1)
#   A2. PAUSE, a SEPARATE PROCESS approving, and RESUME — twice (requirements, then
#       release) — replacing the single pre-answered invocation in the original acceptance
#       list, which demonstrates neither a pause nor a resume.
#    3. the final resuming command reaches 7/7, exit 0, and prints the ledger itself,
#       naming the responder and reading "approved" — not "None"                 (G2, G4)
#    4. the ledger header showing the real project key, not "fake-project"       (G3)
#    5. a rejection check: --answer release=reject -> outcome=fail, exit 1, rework.started
#    6. steps 1 and A2 repeated under env -i with every PAPERCLIP_* variable stripped ->
#       still 7/7, exit 0
#
# This demonstrates standalone local workflow operation. The forge is a fake: CI is not
# verified, and nothing here has been delivered against a real repository. Real-repository
# CI is Pilot C, which is on hold. (A4)
set -e
D=$(cd "$(dirname "$0")" && pwd)
CORE=${CORE:-$(cd "$D/.." && pwd)}
WORK=$D/work
VENV=$D/.venv-clean-install
rm -rf "$WORK" "$VENV"; mkdir -p "$WORK/approve" "$WORK/reject" "$WORK/scrubbed"

echo "### core under test"
(cd "$CORE" && echo "  commit $(git rev-parse HEAD)")
echo

echo "========================================================================"
echo " A1. A clean install: fresh, empty virtualenv, nothing preinstalled."
echo "========================================================================"
echo "### python3 -m venv (empty — no packages carried over from outside it)"
python3 -m venv "$VENV"
PY=$VENV/bin/python3
"$PY" -V
echo "### before install: PyYAML/jsonschema are NOT importable in this venv"
"$PY" -c "import yaml" 2>&1 | tail -1 || true
echo "### pip install -r requirements.txt (the file G6 adds)"
"$PY" -m pip install --quiet --disable-pip-version-check -r "$CORE/requirements.txt"
"$PY" -m pip show PyYAML jsonschema | grep -E "^(Name|Version):"
echo "### now importable, from inside the venv that just installed them"
"$PY" -c "import yaml, jsonschema; print('  yaml', yaml.__version__, '/ jsonschema importable: ok')"
echo
echo "### everything from here on runs with this venv's python3 only."
echo

echo "========================================================================"
echo " 1. delivery init (no hand-authored config.yaml — first file in the directory)"
echo "========================================================================"
(cd "$WORK/approve" && "$PY" "$CORE/bin/delivery" init)
echo
echo "### delivery validate (the scaffolded config, unedited)"
(cd "$WORK/approve" && "$PY" "$CORE/bin/delivery" validate)
echo

echo "========================================================================"
echo " A2. Pause at requirements; a SEPARATE process approves; resume; pause at"
echo "     release; a SEPARATE process approves; resume to completion."
echo "========================================================================"
# From here on, several steps are EXPECTED to exit non-zero (a pause is exit 2, a rejection
# is exit 1) — each one's exit code is captured and printed explicitly right after it runs,
# which is this transcript's actual check, not `set -e` aborting the script early.
set +e
echo "### A2.1 no --answer at all: must pause at requirements, write nothing further"
(cd "$WORK/approve" && "$PY" "$CORE/bin/delivery" run --target . --work-item local-mvp \
   --short-name "local mvp check"); echo "EXIT=$?"
echo
echo "### A2.2 a NEW process approves requirements: resumes, runs ahead, pauses at release"
(cd "$WORK/approve" && "$PY" "$CORE/bin/delivery" run --target . --work-item local-mvp \
   --short-name "local mvp check" --answer requirements=approve) ; echo "EXIT=$?"
echo
echo "### A2.3 a NEW process approves release: resumes to completion (note 'already done'"
echo "###      for every stage settled by the two calls above) -- 7/7, exit 0, and THIS is"
echo "###      the one command whose own ledger output is below (G4) -- no separate"
echo "###      'delivery ledger' call anywhere in this transcript"
run_out=$(cd "$WORK/approve" && "$PY" "$CORE/bin/delivery" run --target . --work-item local-mvp \
   --short-name "local mvp check" --answer release=approve \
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
(cd "$WORK/reject" && "$PY" "$CORE/bin/delivery" init >/dev/null)
(cd "$WORK/reject" && "$PY" "$CORE/bin/delivery" run --target . --work-item local-reject \
   --short-name "reject check" \
   --answer requirements=approve --answer release=reject); echo "EXIT=$?"
echo
echo "### the rejection, as recorded on the append-only trail"
"$PY" - "$WORK/reject" <<'PY'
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
echo " 6. Steps 1 and A2 again, scrubbed: no PAPERCLIP_* variable, minimal PATH."
echo "========================================================================"
echo "### env -i PATH=<this venv's bin>:/usr/bin:/bin -- no platform url, no key, no"
echo "###    account, no token. bin/delivery puts the core on sys.path itself -- no"
echo "###    PYTHONPATH needed; PATH only has to resolve THIS venv's python3, which is"
echo "###    the one with PyYAML/jsonschema installed (the system /usr/bin python3 lacks them)"
SCRUB_PATH="$VENV/bin:/usr/bin:/bin"
(cd "$WORK/scrubbed" && env -i "PATH=$SCRUB_PATH" python3 "$CORE/bin/delivery" init)
echo
echo "### 6b. no --answer: pauses at requirements, scrubbed environment, separate process"
(cd "$WORK/scrubbed" && env -i "PATH=$SCRUB_PATH" python3 "$CORE/bin/delivery" run \
   --target . --work-item scrubbed --short-name "scrubbed check"); echo "EXIT=$?"
echo
echo "### 6c. a NEW scrubbed process approves requirements: resumes, pauses at release"
(cd "$WORK/scrubbed" && env -i "PATH=$SCRUB_PATH" python3 "$CORE/bin/delivery" run \
   --target . --work-item scrubbed --short-name "scrubbed check" \
   --answer requirements=approve); echo "EXIT=$?"
echo
echo "### 6d. a NEW scrubbed process approves release: resumes to completion -- 7/7, exit 0"
(cd "$WORK/scrubbed" && env -i "PATH=$SCRUB_PATH" python3 "$CORE/bin/delivery" run \
   --target . --work-item scrubbed --short-name "scrubbed check" \
   --answer release=approve --generated-at 2026-11-10T20:00:00Z); echo "EXIT=$?"
echo
echo "### confirms no PAPERCLIP_* variable reached the environment any of 6a-6d ran in"
env -i "PATH=$SCRUB_PATH" sh -c 'env | grep -c PAPERCLIP_ || true'
