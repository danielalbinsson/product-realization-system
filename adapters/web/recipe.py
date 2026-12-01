"""Construct an immutable recipe from a reviewed browser-plan record."""
from pathlib import Path
import sys

from delivery.browser_verification import EFFECTS, validate_plan


def recipe(record, *, python=None):
    binding = record['binding']
    plan = validate_plan(binding['plan'])
    root = Path(__file__).resolve().parent
    python = str(Path(python or sys.executable).absolute())
    return {'schema_version': 1, 'id': 'local-web-browser-v1',
            'title': 'Verify the reviewed local-web behavior',
            'description': 'Execute a strict semantic browser plan against isolated candidate copies; produce actual machine observations without editing original source/data.',
            'effects': EFFECTS,
            'checks': [{'id': case['id'], 'title': case['title']} for case in plan['cases']],
            'argv': [python, '{recipe_root}/runner.py', '--target', '{target}', '--output', '{output}',
                     '--spec', '{recipe_root}/spec.json', '--core', str(root.parent.parent), '--python', python],
            'files': [{'source': str(root / 'runner.py'), 'path': 'runner.py'},
                      {'source': record['spec_path'], 'path': 'spec.json'}, *record.get('starter_files', [])],
            'timeout_seconds': 600 if record.get('starter_files') else 180}
