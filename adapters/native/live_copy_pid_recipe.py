#!/usr/bin/env python3
"""Render a reviewed live prerequisite recipe; never register or run it."""
import argparse
import json
from pathlib import Path
import sys

if __package__:
    from .live_copy_pid import validate_prior
else:
    from live_copy_pid import validate_prior


def recipe(*, python, cargo, prior_binding):
    root = Path(__file__).resolve().parent
    binding_path = Path(prior_binding).resolve(strict=True)
    binding = json.loads(binding_path.read_text())
    validate_prior(binding, Path(binding['target']))
    names = ('live_copy_pid.py', 'copy_pid.py', 'port_filter.py', 'copy_pid_receiver.swift', 'macos_capture.swift')
    return dict(schema_version=1, id='native-live-copy-pid', title='Verify Copy PID on a controlled live OS process',
        description='Preserve prior exact-fixture native proof, then observe the unmodified candidate GUI/CLI against owned OS listeners and exact user paste of the actual PID.',
        effects=[
            'Validate the exact current candidate, definition and prior passed receipt, old frozen recipe/helpers/executable and twelve prior artifact hashes. Copy the prior observations into new immutable evidence; never rewrite them.',
            'Copy Cargo manifests and source byte for byte into owned evidence storage, then compile actual sherlock with cached Cargo --locked --offline. No synthetic App wrapper, new dependencies or product source/run-state edits.',
            'Compile reviewed native observation and guarded paste helpers. Existing screenshot permission is required only during separately approved execution; no Accessibility input or permission grant.',
            'During execution only, start two owned OS processes on assigned loopback ports and launch the actual candidate GUI. Compare its filtered native row with the actual CLI and owned process PID, excluding the unrelated control.',
            'User Copy PID deliberately replaces clipboard text with the actual owned OS PID. Only explicit user paste into the dedicated destination may read text after changed/stable clipboard metadata; no baseline text read, seed, backup, restore or unexpected payload display/logging.',
            'Let previous feedback settle automatically, then verify a recorded normal baseline before asking for one Copy PID click. Allow at most three explicit timing takes, each with one separately timestamped normal-baseline setup photo and at most seventy-nine timed photos within an eight-second measurement target (eighty photos total); retain passed owner/paste and the same owned processes between uncertain takes. Never repeat paste automatically.',
            'Reserve at least half a second or the largest observed full capture-cycle cost before scheduling another photo. OS work may finish late: retain its real image and timestamps, but no timed capture outside the eight-second measurement window can pass. No timestamp is dropped or backfilled.',
            'Capture only the owned application window, never the desktop or paste destination. Persist bounded actual frame times, hashes and OCR diagnostics before any unchanged two-second timing decision, including partial/cancelled takes. Diagnostic OCR may be explicitly compacted with its full-data hash; classification uses the full observations.',
            'Keep at most twelve prior and ten new evidence artifacts, confirm candidate/executable identity, and close/reap only owned resources. No role call, capacity approval, QA resume, criterion waiver, acceptance, commit or release.',
        ],
        checks=[dict(id='native-paste', title='Prior exact fixture owner 991102 native paste proof remains hash-valid'),
                dict(id='native-feedback', title='Prior exact fixture two-second feedback proof remains hash-valid'),
                dict(id='live-owner-match', title='Actual candidate CLI and native GUI match the owned live OS listener PID'),
                dict(id='live-native-paste', title='Guarded user native paste exactly matches the owned live OS PID'),
                dict(id='live-native-feedback', title='Actual live row shows Copied then Copy PID around two seconds')],
        argv=[python, '{recipe_root}/live_copy_pid.py', '--target', '{target}', '--output', '{output}', '--cargo', cargo,
              '--prior-binding', '{recipe_root}/prior_binding.json', '--timeout-seconds', '1200'],
        files=[*[dict(source=str(root/name), path=name) for name in names], dict(source=str(binding_path), path='prior_binding.json')],
        timeout_seconds=1230)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', default=sys.executable); parser.add_argument('--cargo', required=True)
    parser.add_argument('--prior-binding', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.write_text(json.dumps(recipe(python=args.python, cargo=args.cargo, prior_binding=args.prior_binding), indent=2)+'\n')


if __name__ == '__main__': main()
