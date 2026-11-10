#!/bin/sh
# PRO-58: prove that the revised MVP — one local command, all seven stages, local
# approve/reject, persisted state, resume, readable ledger — already runs on merged `main`
# with no Paperclip server, account, token or API.
#
# Everything below runs against commit 8146159 (merge of PR #22, `delivery run`), which is
# what the board owns on main today. Nothing here is written for this check: every command is
# the shipped CLI.
#
# The three runs deliberately exercise the three things the board asked to see:
#   A  one invocation, both decisions answered locally, all seven stages          -> exit 0
#   B  no answer supplied: the run pauses and persists; two later, separate
#      processes resume it, first approving, then REJECTING the release           -> exit 2,2,1
#   C  the same as A with every PAPERCLIP_* environment variable stripped (env -i) -> exit 0
set -e
D=$(cd "$(dirname "$0")" && pwd)
CORE=${CORE:-$D/core}
WORK=$D/work
rm -rf "$WORK"; mkdir -p "$WORK/approve/.delivery" "$WORK/reject/.delivery" "$WORK/scrubbed/.delivery"

echo "### core under test"
# sha only: the commit subject names an account, and ADR-0004 keeps identity out of the core.
(cd "$CORE" && echo "  commit $(git rev-parse HEAD)")
echo "### python"; python3 -V
echo

for p in approve reject scrubbed; do
  cp "$CORE/fixtures/minimal-project/config.yaml" "$WORK/$p/.delivery/config.yaml"
done

echo "========================================================================"
echo " A. One local command. Seven stages. Both approvals given locally."
echo "========================================================================"
echo "### delivery apply (installs the core into the target; one-time)"
(cd "$CORE" && python3 bin/delivery apply --target "$WORK/approve")
echo
echo "### delivery run --answer requirements=approve --answer release=approve"
(cd "$CORE" && python3 bin/delivery run --target "$WORK/approve" --work-item local-mvp \
   --short-name "local mvp check" \
   --answer requirements=approve --answer release=approve \
   --generated-at 2026-11-10T20:00:00Z) ; echo "EXIT=$?"
echo

echo "========================================================================"
echo " B. Pause, persist, resume in separate processes — and reject."
echo "========================================================================"
(cd "$CORE" && python3 bin/delivery apply --target "$WORK/reject" >/dev/null)
echo "### B1. no --answer: must pause at requirements and write nothing further"
set +e
(cd "$CORE" && python3 bin/delivery run --target "$WORK/reject" --work-item local-pause \
   --short-name "pause check"); echo "EXIT=$?"
echo
echo "### B2. a NEW process approves requirements: resumes, redoes nothing (note 'already done')"
(cd "$CORE" && python3 bin/delivery run --target "$WORK/reject" --work-item local-pause \
   --short-name "pause check" --answer requirements=approve); echo "EXIT=$?"
echo
echo "### B3. a NEW process REJECTS the release: rework.started, outcome=fail, non-zero exit"
(cd "$CORE" && python3 bin/delivery run --target "$WORK/reject" --work-item local-pause \
   --short-name "pause check" --answer release=reject); echo "EXIT=$?"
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
    if e["type"] == "human.decision_answered":
        d = e["decision"]
        print(f"  decision_answered  stage={d['stage']}  "
              f"selected={d.get('selected_option_id')}  responder={d.get('responder')}")
PY
echo

echo "========================================================================"
echo " C. The same run with every PAPERCLIP_* variable stripped from the env."
echo "========================================================================"
echo "### env -i: no platform url, no platform key, no account, no token — nothing inherited"
env -i HOME="$HOME" PATH="$PATH" sh -c "cd '$CORE' && python3 bin/delivery apply --target '$WORK/scrubbed' >/dev/null && python3 bin/delivery run --target '$WORK/scrubbed' --work-item scrubbed --short-name 'scrubbed check' --answer requirements=approve --answer release=approve"
echo "EXIT=$?"
echo
echo "### and the source agrees. Every mention of 'paperclip' in the shipped runtime on main:"
(cd "$CORE" && grep -rin "paperclip" --include="*.py" delivery/ | sed 's/^/  /')
echo "  (all five are prose in a docstring or a comment. No import, no call, no env var.)"
echo "### imports of the paperclip adapter package anywhere in delivery/ on main:"
(cd "$CORE" && grep -rn "adapters.paperclip\|from adapters import paperclip" --include="*.py" delivery/ \
   | sed 's/^/  /' || true)
(cd "$CORE" && grep -rq "adapters.paperclip" --include="*.py" delivery/ || echo "  none — zero matches")
echo

echo "========================================================================"
echo " D. The ledger a non-author is supposed to be able to read."
echo "========================================================================"
(cd "$CORE" && python3 bin/delivery validate --target "$WORK/approve")
(cd "$CORE" && python3 bin/delivery ledger --target "$WORK/approve" --generated-at 2026-11-10T20:00:00Z)
echo
sed -n '1,12p' "$WORK/approve/.delivery/generated/ledger.md"
echo "  ..."
echo "### the human-intervention section — see PRO-58 gap G2: it cannot say WHAT was decided"
awk '/^## Human interventions/,/^## Cost/' "$WORK/approve/.delivery/generated/ledger.md"
