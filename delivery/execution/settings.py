"""Explicit, immutable model routing for the local Codex execution harness.

Profiles contain environment-variable names, never credential values. A profile
does not validate account access or a model's tool/schema compatibility.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat


class SettingsError(ValueError):
    """A safe operator-facing configuration error, without supplied values."""


PROVIDERS = {'codex-login', 'openai-api', 'openrouter', 'claude-login', 'claude-openrouter'}
_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}\Z')
_ENV_NAME = re.compile(r'[A-Z_][A-Z0-9_]{0,79}\Z')
_RESERVED_ENV = {
    'PATH', 'HOME', 'SHELL', 'USER', 'LOGNAME', 'TMPDIR', 'TMP', 'TEMP',
    'LANG', 'LC_ALL', 'LC_CTYPE', 'SYSTEMROOT', 'ENV', 'BASH_ENV', 'ZDOTDIR',
    'PYTHONPATH', 'PYTHONHOME', 'NODE_OPTIONS', 'SSL_CERT_FILE', 'SSL_CERT_DIR',
    'REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE', 'HTTP_PROXY', 'HTTPS_PROXY', 'IFS', 'CDPATH',
    'ALL_PROXY', 'NO_PROXY', 'GIT_CONFIG', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM',
}
_BASE_URLS = {'openai-api': 'https://api.openai.com/v1',
              'openrouter': 'https://openrouter.ai/api/v1',
              'claude-openrouter': 'https://openrouter.ai/api'}
_DEFAULT_KEYS = {'openai-api': 'OPENAI_API_KEY', 'openrouter': 'OPENROUTER_API_KEY',
                 'claude-openrouter': 'OPENROUTER_API_KEY'}


def _usable_credential(value: str) -> bool:
    return (bool(value.strip()) and len(value) <= 8192
            and not any(ord(character) < 32 or ord(character) == 127 for character in value))


@dataclass(frozen=True)
class ExecutionSettings:
    provider: str = 'codex-login'
    model: str | None = None
    api_key_env: str | None = None

    def __post_init__(self):
        if not isinstance(self.provider, str) or self.provider not in PROVIDERS:
            raise SettingsError('Choose a supported Codex or Claude execution provider.')
        if self.model is not None and (not isinstance(self.model, str) or not _MODEL.fullmatch(self.model)):
            raise SettingsError('The execution model must be a model identifier without spaces or control characters.')
        if self.provider in {'openrouter', 'claude-openrouter'} and not self.model:
            raise SettingsError('OpenRouter requires an explicit model identifier supporting the selected harness and structured outputs.')
        if self.provider in {'codex-login', 'claude-login'} and self.api_key_env is not None:
            raise SettingsError('A login profile uses the local CLI login, not an API-key environment variable.')
        if self.api_key_env is not None and (
                not isinstance(self.api_key_env, str) or not _ENV_NAME.fullmatch(self.api_key_env)
                or not self.api_key_env.endswith(('_KEY', '_TOKEN'))
                or self.api_key_env in _RESERVED_ENV
                or self.api_key_env.startswith(('CODEX_', 'LD_', 'DYLD_', 'GIT_', 'PYTHON', 'NODE_', 'LC_', 'XDG_'))):
            raise SettingsError('Choose a dedicated uppercase environment-variable name ending in _KEY or _TOKEN, not a runtime setting.')

    def credential_env_name(self) -> str | None:
        return self.api_key_env or _DEFAULT_KEYS.get(self.provider)

    @property
    def harness(self) -> str:
        return 'claude-code' if self.provider.startswith('claude-') else 'codex'

    @property
    def model_binary(self) -> str:
        return 'claude' if self.harness == 'claude-code' else 'codex'

    def binding_view(self) -> dict:
        """Stable credential-free routing authority for a newly created run."""
        return {'schema_version': 1, 'provider': self.provider, 'model': self.model,
                'api_key_env': self.credential_env_name(), 'base_url': _BASE_URLS.get(self.provider),
                'harness': self.harness, 'check_runner': 'codex'}

    def public_view(self) -> dict:
        result = {'schema_version': 1, 'provider': self.provider, 'model': self.model,
                'api_key_env': self.credential_env_name(), 'base_url': _BASE_URLS.get(self.provider),
                'harness': self.harness, 'check_runner': 'codex',
                'compatibility': 'Local Codex login' if self.provider == 'codex-login' else
                'Explicit Responses API route; model and credentials require a live verification.'}
        if self.harness == 'claude-code':
            result.update(execution_mode='Bounded text snapshot with validated host-applied edits; model tools disabled.',
                          compatibility='Local Claude login; bounded text-repository adapter requires a live trial.' if self.provider == 'claude-login' else
                          'Explicit Anthropic-compatible OpenRouter route; account/model compatibility requires a live trial.')
        return result

    def preflight(self) -> dict:
        name = self.credential_env_name()
        if name is None:
            label = 'Claude' if self.harness == 'claude-code' else 'Codex'
            command = 'claude auth status' if self.harness == 'claude-code' else 'codex login status'
            return {'ready': True, 'credential': self.provider, 'api_key_env': None,
                    'key_present': None, 'verified': False,
                    'message': f'Uses the local {label} login. Check {command} before starting work.'}
        value = os.environ.get(name, '')
        present = _usable_credential(value)
        return {'ready': present, 'credential': 'environment', 'api_key_env': name,
                'key_present': present, 'verified': False,
                'message': f'{name} is present; account and model access remain unverified.' if present else
                f'Set {name} in the dashboard process environment before requesting AI work.'}

    def credential_environment(self) -> dict[str, str]:
        name = self.credential_env_name()
        if name is None:
            return {}
        value = os.environ.get(name, '')
        if not _usable_credential(value):
            raise SettingsError(f'Set {name} before requesting AI work. Credential values belong in the environment, not the profile.')
        return {name: value}

    def cli_flags(self) -> list[str]:
        if self.harness != 'codex':
            raise SettingsError('Claude profiles require the Claude execution adapter.')
        flags = []
        if self.provider != 'codex-login':
            provider_id = 'delivery_openai_api' if self.provider == 'openai-api' else 'delivery_openrouter'
            fields = {'name': 'Delivery OpenAI API' if self.provider == 'openai-api' else 'Delivery OpenRouter',
                      'base_url': _BASE_URLS[self.provider], 'env_key': self.credential_env_name(),
                      'wire_api': 'responses', 'requires_openai_auth': False, 'supports_websockets': False}
            # JSON string quoting is valid TOML basic-string quoting. Boolean values
            # are serialized separately; no supplied fragment becomes TOML syntax.
            table = ','.join(f'{key}={json.dumps(value)}' for key, value in fields.items())
            flags.extend(['-c', f'model_provider={json.dumps(provider_id)}',
                          '-c', f'model_providers.{provider_id}={{{table}}}'])
        if self.model is not None:
            flags.extend(['--model', self.model])
        return flags


def load_settings(path: Path | None = None) -> ExecutionSettings:
    if path is None:
        return ExecutionSettings()
    path = Path(path).expanduser()
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'r', encoding='utf-8') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 16_384:
                raise SettingsError('Execution settings must be a regular JSON file of at most 16 KiB, not a symlink.')
            content = stream.read(16_385)
            if len(content.encode()) > 16_384:
                raise SettingsError('Execution settings exceed the 16 KiB profile bound.')
            value = json.loads(content, object_pairs_hook=_unique_object)
    except SettingsError:
        raise
    except (OSError, UnicodeError, ValueError):
        raise SettingsError('Execution settings could not be read as a valid JSON profile.') from None
    if (not isinstance(value, dict) or set(value) - {'schema_version', 'provider', 'model', 'api_key_env'}
            or not {'schema_version', 'provider'} <= set(value)
            or type(value['schema_version']) is not int or value['schema_version'] != 1):
        raise SettingsError('Execution settings require schema_version 1 and provider, with optional model and api_key_env names only.')
    return ExecutionSettings(provider=value['provider'], model=value.get('model'), api_key_env=value.get('api_key_env'))


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SettingsError('Execution settings contain duplicate fields.')
        result[key] = value
    return result
