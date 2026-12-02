#!/usr/bin/env python3
"""Render a reviewed native Copy PID recipe; never register or execute it."""
import argparse
import json
from pathlib import Path
import sys


def recipe(*, python, cargo):
    root = Path(__file__).resolve().parent
    files = ('copy_pid.py', 'copy_pid_fixture.rs', 'copy_pid_receiver.swift', 'port_filter.py', 'macos_capture.swift')
    return dict(schema_version=1, id='native-copy-pid', title='Verify native fixture Copy PID and feedback',
        description='A separately attributed native fixture includes the candidate GUI bytes unchanged. Observe exact user paste and timestamped native row feedback; this is not live OS process discovery.',
        effects=[
            'Copy candidate source into protected evidence storage and compile a separately labelled fixture binary with Cargo --locked --offline; no product source is changed.',
            'Compile reviewed Swift capture and paste helpers locally. No network download, Accessibility input or permission grant is performed.',
            'Launch owned native fixture and dedicated paste windows. Read clipboard ownership metadata before copying, not its contents. User Copy PID changes the clipboard to synthetic fixture text 991102.',
            'Only an explicit user paste after clipboard ownership changed may read text. Refuse unchanged metadata; reject unexpected text without displaying, logging or persisting it. No pre-test clipboard read, seed, backup or restore.',
            'Capture only the owned fixture window for an eight-second bounded sequence; inspect native text and timestamp uncertainty for the existing two-second feedback. The paste destination and OS desktop are never captured.',
            'Record hashes, fixture/build attribution, exact-match decisions, native observations and bounded owned-process cleanup. No QA call, call-limit increase, resume, criterion waiver, acceptance or publication is performed.',
        ],
        checks=[dict(id='native-paste', title='Native fixture owner 991102 pastes exactly six PID bytes'),
                dict(id='native-feedback', title='Only the copied native row confirms, then visibly returns around two seconds')],
        argv=[python, '{recipe_root}/copy_pid.py', '--target', '{target}', '--output', '{output}', '--cargo', cargo, '--timeout-seconds', '1200'],
        files=[dict(source=str(root/name), path=name) for name in files], timeout_seconds=1230)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--python', default=sys.executable)
    p.add_argument('--cargo', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    args.output.write_text(json.dumps(recipe(python=args.python, cargo=args.cargo), indent=2)+'\n')


if __name__ == '__main__':
    main()
