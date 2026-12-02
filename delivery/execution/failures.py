"""Classify a few known runtime signatures without exposing private stderr."""
from __future__ import annotations


def runtime_failure(stderr, *, model_started=False, default='runtime_cli_failed'):
    if isinstance(stderr, bytes):
        stderr = stderr[:65536].decode('utf-8', errors='replace')
    text = stderr[:65536].casefold() if isinstance(stderr, str) else ''
    if 'bun' in text and any(word in text for word in ('panic', 'segmentation', 'sigtrap', 'crash', 'trace trap')):
        code, message = 'bun_seatbelt_crash', 'Bun crashed under the required macOS Seatbelt boundary.'
        remediation = 'Use a supported native Claude Code installation and review the runtime with your administrator. The factory will not broaden the sandbox or retry outside it.'
    elif 'openssl.cnf' in text and any(word in text for word in ('permission denied', 'operation not permitted', 'denied')):
        code, message = 'tls_configuration_denied', 'The CLI could not read required TLS configuration inside confinement.'
        remediation = 'Review the specific system TLS requirement with your administrator. No additional filesystem access was granted.'
    elif any(word in text for word in ('proxy connect aborted', 'proxy connect failed', 'tunnel connection failed')):
        code, message = 'proxy_connect_aborted', 'The configured runtime proxy connection was aborted.'
        remediation = 'Review the selected provider and organization proxy requirements. No unrestricted network fallback was attempted.'
    elif 'responses websocket' in text and any(word in text for word in ('failed', 'error', 'connect')):
        code, message = 'provider_transport_failed', 'The selected provider transport could not connect.'
        remediation = 'Check the pinned execution profile and account/network setup. Model access remains unverified.'
    else:
        code, message = default, 'The selected CLI did not complete inside its required runtime boundary.'
        remediation = 'Run delivery doctor with the selected execution profile. Review company policy, runtime requirements and private diagnostics; no unrestricted fallback is available.'
    if not model_started:
        message += ' No model request was made.'
    return {'ready': False, 'code': code, 'message': message, 'remediation': remediation, 'model_verified': False}
