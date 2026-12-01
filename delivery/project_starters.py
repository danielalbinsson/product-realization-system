"""Finite reviewed starter catalog and transparent, model-free suggestions."""
from __future__ import annotations
import re
from pathlib import Path
from delivery.work import WorkError

STARTERS = {
    'local-web-v1': {'directory': 'local-web', 'id': 'local-web-v1', 'name': 'Local web app', 'kind': 'web', 'runtime': 'python', 'description': 'Python standard-library server and HTML/CSS/JavaScript with no dependency installation.'},
    'rust-cli-v1': {'directory': 'rust-cli', 'id': 'rust-cli-v1', 'name': 'Rust CLI', 'kind': 'cli', 'runtime': 'rust', 'description': 'Portable dependency-free terminal tool with formatting, Clippy, tests and CLI smoke checks.'},
    'react-ts-v1': {'directory': 'react-ts', 'id': 'react-ts-v1', 'name': 'React + TypeScript', 'kind': 'web', 'runtime': 'node', 'description': 'Interactive browser app built with React and Vite.'},
    'next-ts-v1': {'directory': 'next-ts', 'id': 'next-ts-v1', 'name': 'Next.js + TypeScript', 'kind': 'web', 'runtime': 'node', 'description': 'React app with server rendering and App Router.'},
    'node-api-ts-v1': {'directory': 'node-api-ts', 'id': 'node-api-ts-v1', 'name': 'Node.js + TypeScript API', 'kind': 'api', 'runtime': 'node', 'description': 'Local JSON API with typed handlers and HTTP tests.'},
}


def dependency_effects(starter_id):
    if STARTERS[starter_id]['runtime'] != 'node':
        return []
    return ['Download the exact reviewed npm lockfile dependencies into this project only using npm ci --ignore-scripts --no-audit --no-fund.',
            'Contact https://registry.npmjs.org only for dependency downloads; use an isolated project npm cache and empty npm configuration.',
            'Run no package lifecycle scripts, global or OS installers; freeze installed dependency bytes for later checks.']


def catalog():
    from delivery.project_prerequisites import requirement_specs
    return [{key: value for key, value in item.items() if key != 'directory'} |
            {'prerequisites': requirement_specs(item['id']), 'dependency_effects': dependency_effects(item['id'])}
            for item in STARTERS.values()]


def recommend(fields):
    text = ' '.join(fields.get(key, '') for key in ('name', 'problem', 'feature')).lower()
    if re.search(r'\b(rust|cli|terminal|command.line)\b', text):
        starter_id, reason = 'rust-cli-v1', 'Your idea mentions a terminal tool or Rust; a dependency-free CLI fits that interface.'
    elif re.search(r'\b(next\.?js|nextjs|ssr|server[ .-]?render(?:ed|ing)?|full[ .-]?stack|seo)\b', text):
        starter_id, reason = 'next-ts-v1', 'Your idea mentions Next.js, server rendering, or a full-stack web app.'
    elif re.search(r'\b(api|backend|webhook|endpoint)\b', text):
        starter_id, reason = 'node-api-ts-v1', 'Your idea describes an API or backend endpoint rather than a browser interface.'
    elif re.search(r'\b(react|dashboard|interactive|spa|kanban|front[ .-]?end)\b', text):
        starter_id, reason = 'react-ts-v1', 'Your idea describes an interactive browser interface; React and Vite fit that interaction.'
    else:
        starter_id, reason = 'local-web-v1', 'A small local web app is the simplest starting point when no framework-specific need is stated.'
    return {'id': starter_id, 'reason': reason, 'method': 'rules',
            'alternatives': [{'id': item['id'], 'name': item['name']} for item in STARTERS.values() if item['id'] != starter_id]}


def chosen(fields):
    # Absence preserves every legacy saved intake and approved snapshot.
    selection = 'legacy' if 'starter_id' not in fields else 'automatic' if fields['starter_id'] == '' else 'explicit'
    starter_id = 'local-web-v1' if selection == 'legacy' else fields['starter_id'] or recommend(fields)['id']
    if starter_id not in STARTERS:
        raise WorkError('Choose a known starter profile or automatic recommendation.')
    return next(item for item in catalog() if item['id'] == starter_id) | {'selection': selection}
