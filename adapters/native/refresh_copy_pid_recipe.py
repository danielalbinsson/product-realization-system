#!/usr/bin/env python3
"""Render a fresh Copy PID verification recipe without registering or executing it."""
import argparse
import json
from pathlib import Path
import sys
if __package__:
    from .refresh_copy_pid import validate_binding
else:
    from refresh_copy_pid import validate_binding


def recipe(*, python, cargo, binding):
    root = Path(__file__).resolve().parent
    binding = Path(binding).resolve(strict=True)
    value = json.loads(binding.read_text())
    validate_binding(value, Path(value['target']))
    names = ('refresh_copy_pid.py', 'live_copy_pid.py', 'copy_pid.py', 'copy_pid_fixture.rs',
        'port_filter.py', 'copy_pid_receiver.swift', 'macos_capture.swift')
    return dict(schema_version=1, id='native-refresh-copy-pid', title='Verify Copy PID in the updated app',
        description='The app changed after the fix. Collect fresh exact-fixture and real-process proof for this version; earlier evidence stays in history.',
        effects=[
            'Bind every new observation to the current approved candidate, definition and paused QA run. Preserve earlier evidence unchanged; do not reuse its pass statuses.',
            'Copy candidate manifests/source into owned storage and compile offline with cached Cargo --locked --offline: a labelled synthetic fixture using unchanged GUI code and the actual sherlock CLI/GUI. No product edits or new dependencies.',
            'Compile reviewed native observation and guarded paste helpers. Existing screenshot permission is required only when you start verification. No Accessibility input or permission grant.',
            'First open the labelled fixture: deliberately Copy PID 991102 and paste into the guarded destination. Then record only its window to verify two-second feedback and that the second row stays unchanged. This PID is synthetic, not an OS process.',
            'Next start two owned loopback listeners and the actual app. Check the exact filters and real listener PID against the CLI; deliberately copy that PID and paste into the guarded destination. Control listener must remain absent.',
            'Only explicit user paste after changed/stable clipboard metadata reads text. Copy PID replaces clipboard contents. No pre-test text read, seed, backup, restore or unexpected payload display/logging.',
            'For each timing check, settle automatically, capture a normal baseline, then show the click-now message during an eight-second recording. At most three explicit takes and eighty photos per take. OCR runs after recording; original uncertainty and two-second bounds remain unchanged.',
            'Capture only owned app windows, never the desktop or paste destination. Persist bounded real capture times, frame hashes and OCR diagnostics, including failed/cancelled takes. Synthetic fixture and real-process evidence remain clearly attributed.',
            'Close/reap only owned apps, paste destinations and listeners within the shared deadline. No AI role call, capacity change, QA resume, acceptance, commit or release.',
        ],
        checks=[dict(id='native-paste', title='Updated fixture pastes exactly 991102'),
            dict(id='native-feedback', title='Updated fixture confirms only the clicked row for about two seconds'),
            dict(id='live-owner-match', title='Updated app and CLI match the owned real listener PID'),
            dict(id='live-native-paste', title='Updated app pastes exactly the owned real PID'),
            dict(id='live-native-feedback', title='Updated live row confirms for about two seconds')],
        argv=[python, '{recipe_root}/refresh_copy_pid.py', '--target', '{target}', '--output', '{output}',
            '--cargo', cargo, '--binding', '{recipe_root}/fresh_binding.json', '--timeout-seconds', '1500'],
        files=[*[dict(source=str(root/name), path=name) for name in names],
            dict(source=str(binding), path='fresh_binding.json')], timeout_seconds=1530)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--cargo', required=True)
    parser.add_argument('--binding', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.write_text(json.dumps(recipe(python=args.python, cargo=args.cargo, binding=args.binding), indent=2)+'\n')


if __name__ == '__main__':
    main()
