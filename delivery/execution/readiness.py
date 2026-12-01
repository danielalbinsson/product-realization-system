"""Sanitized startup diagnostics; callers inject the platform-owned probe.

This module never starts a CLI or a model. The probe runs explicitly at startup
or in doctor, not while the dashboard projects saved state.
"""
from __future__ import annotations


def runtime_diagnostic(binary, settings, probe=None):
    fallback = {'status': 'blocked', 'code': 'runtime_unverified',
                'account_type': 'unknown', 'auth': 'unverified', 'confinement': 'unavailable',
                'message': 'Claude runtime readiness could not be verified.',
                'remediation': 'Run delivery doctor with the selected execution config. Review docs/claude-organization.md for setup and administrator requirements.',
                'model_verified': False}
    if probe is None or not binary:
        return fallback
    try:
        result = probe(binary, settings)
        if not isinstance(result, dict):
            return fallback
        if (result.get('status') not in {'ready', 'blocked'}
                or result.get('account_type') not in {'team', 'enterprise', 'pro', 'max', 'personal', 'api', 'unknown'}
                or result.get('auth') not in {'ready', 'missing', 'expired', 'unverified'}
                or result.get('confinement') not in {'verified', 'unavailable', 'failed'}):
            return fallback
        for key in ('code', 'message', 'remediation'):
            if (not isinstance(result.get(key), str) or len(result[key]) > 2000
                    or any(ord(char) < 32 or ord(char) == 127 for char in result[key])):
                return fallback
        if result['status'] == 'ready' and (result['auth'] != 'ready' or result['confinement'] != 'verified'
                                           or result['account_type'] == 'unknown'):
            return fallback
        return {key: result[key] for key in fallback if key != 'model_verified'} | {'model_verified': False}
    except (ValueError, OSError):
        return fallback
