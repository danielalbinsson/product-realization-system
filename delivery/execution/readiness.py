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


# These helpers orchestrate platform-owned model-free probes; no CLI or model
# process is constructed here, and no credential value enters a saved binding.
def execution_binding(executor):
    from delivery.execution.port import ExecutionNotStarted
    from delivery.execution.settings import ExecutionSettings
    hook = getattr(executor, 'execution_binding', None)
    if hook is None:
        return None  # Existing fixture/custom ports keep their legacy contract.
    binding = hook()
    if not isinstance(binding, dict) or set(binding) != {'schema_version', 'provider', 'model', 'api_key_env', 'base_url', 'harness', 'check_runner'}:
        raise ExecutionNotStarted('Execution routing could not be verified.', code='execution_profile_invalid')
    try:
        settings = ExecutionSettings(provider=binding['provider'], model=binding['model'], api_key_env=binding['api_key_env'])
    except (ValueError, TypeError):
        raise ExecutionNotStarted('Execution routing could not be verified.', code='execution_profile_invalid') from None
    if binding != settings.binding_view():
        raise ExecutionNotStarted('Execution routing could not be verified.', code='execution_profile_invalid')
    return binding.copy()


def check_execution(executor, expected_binding=None, *, legacy=False, checks_only=False):
    from delivery.execution.port import ExecutionNotStarted
    binding = execution_binding(executor)
    if expected_binding is not None and binding != expected_binding:
        raise ExecutionNotStarted('The selected execution profile does not match this saved run. No provider switch or role dispatch occurred.',
                                  code='execution_profile_mismatch', remediation='Restart with the matching --execution-config. Switching a saved run to a different profile is not supported.')
    if legacy and binding is not None and expected_binding is None and not getattr(executor, 'execution_explicit', False):
        raise ExecutionNotStarted('This legacy run has no pinned execution profile. Choose its intended route explicitly before continuing.',
                                  code='execution_profile_unbound', remediation='Pass --execution-config with the intended saved settings, or continue from a dashboard showing that selected profile. The historical run definition is not rewritten.')
    hook = getattr(executor, 'preflight', None)
    if hook is None:
        return {'binding': binding, 'legacy_unbound': bool(legacy and expected_binding is None),
                'diagnostic': {'ready': True, 'code': 'legacy_execution_port', 'message': 'Custom execution port has no managed runtime probe.', 'remediation': '', 'model_verified': False}}
    result = hook(checks_only=checks_only)
    if (not isinstance(result, dict) or type(result.get('ready')) is not bool
            or any(not isinstance(result.get(key), str) or len(result[key]) > 2000
                   or any(ord(char) < 32 or ord(char) == 127 for char in result[key])
                   for key in ('code', 'message', 'remediation'))):
        raise ExecutionNotStarted('The model-free runtime readiness result was unavailable.', code='runtime_unverified', remediation='Run delivery doctor with the selected execution profile before retrying.')
    diagnostic = {key: result[key] for key in ('ready', 'code', 'message', 'remediation')}
    diagnostic['model_verified'] = False
    if not diagnostic['ready']:
        raise ExecutionNotStarted(diagnostic['message'], code=diagnostic['code'], remediation=diagnostic['remediation'])
    return {'binding': binding, 'diagnostic': diagnostic, 'legacy_unbound': bool(legacy and expected_binding is None)}
