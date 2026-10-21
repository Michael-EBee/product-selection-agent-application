"""Windows setup is tested with explicit dummy secrets; never a real credential."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools/glm-credential.ps1'
POWERSHELL = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI and ACL setup')


def run_setup(tmp_path, code):
    driver = tmp_path / 'check.ps1'
    driver.write_text("$ErrorActionPreference = 'Stop'\n. '" + str(SCRIPT) + "'\n" + code, encoding='utf-8-sig')
    return subprocess.run([str(POWERSHELL), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(driver)],
                          capture_output=True, text=True, timeout=30)


def test_dummy_secret_is_encrypted_restricted_and_not_overwritten(tmp_path):
    folder = tmp_path / 'private'
    result = run_setup(tmp_path, r"""
$folder = 'DESTINATION'
$secret = ConvertTo-SecureString 'FAKE_TEST_ONLY_NotAKey' -AsPlainText -Force
try {
    $path = Save-GlmCredential -Directory $folder -Secret $secret
    $encrypted = [IO.File]::ReadAllText($path)
    $restored = ConvertTo-SecureString $encrypted
    try { $matches = [Net.NetworkCredential]::new('', $restored).Password -ceq 'FAKE_TEST_ONLY_NotAKey' }
    finally { $restored.Dispose() }
    $refused = $false
    try { Save-GlmCredential -Directory $folder -Secret $secret | Out-Null } catch { $refused = $true }
    $acl = Get-Acl -LiteralPath $folder
    $sids = @($acl.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value })
    $me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    @{ restored=$matches; protected=$acl.AreAccessRulesProtected;
       private=(@($sids | Where-Object { $_ -notin @($me,'S-1-5-18') }).Count -eq 0);
       refused=$refused; encrypted=(-not $encrypted.Contains('FAKE_TEST_ONLY_NotAKey')) } | ConvertTo-Json -Compress
} finally { $secret.Dispose() }
""".replace('DESTINATION', str(folder)))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {'restored': True, 'protected': True, 'private': True,
                                        'refused': True, 'encrypted': True}
    assert 'FAKE_TEST_ONLY_NotAKey' not in result.stdout + result.stderr


def test_worker_receives_only_temporary_environment_and_cannot_echo_key(tmp_path):
    child = tmp_path / 'child.py'
    child.write_text("""import json, os
assert os.environ['ZAI_API_KEY'] == 'FAKE_TEST_ONLY_ChildKey'
assert os.environ['SELECTION_AI_MODE'] == 'glm'
assert os.environ['SELECTION_AI_ALLOW_SEND'] == 'synthetic-only'
assert os.environ['SELECTION_AI_TIMEOUT_SECONDS'] == '60'
print('FAKE_TEST_ONLY_ChildKey')
raise SystemExit(0)
""", encoding='utf-8')
    code = r"""
$secret = ConvertTo-SecureString 'FAKE_TEST_ONLY_ChildKey' -AsPlainText -Force
try {
    $path = Save-GlmCredential -Directory 'DIRECTORY' -Secret $secret
    $before = $env:ZAI_API_KEY
    $exitCode = Invoke-GlmChild -CredentialPath $path -Python 'PYTHON' -Script 'CHILD' -DataDirectory 'DATA'
    @{ exit_code=$exitCode; unchanged=($env:ZAI_API_KEY -ceq $before) } | ConvertTo-Json -Compress
} finally { $secret.Dispose() }
"""
    code = code.replace('DIRECTORY', str(tmp_path / 'private')).replace('PYTHON', sys.executable)
    code = code.replace('CHILD', str(child)).replace('DATA', str(tmp_path))
    result = run_setup(tmp_path, code)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {'exit_code': 0, 'unchanged': True}
    assert 'FAKE_TEST_ONLY_ChildKey' not in result.stdout + result.stderr
