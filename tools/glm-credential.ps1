param([ValidateSet('Status', 'ConfigureAndRun')][string]$Action = 'Status')

$ErrorActionPreference = 'Stop'
# A Windows PowerShell child can inherit a PowerShell 7 module search path.
Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Security/Microsoft.PowerShell.Security.psd1') -ErrorAction Stop

function Save-GlmCredential([string]$Directory, [Security.SecureString]$Secret) {
    if ($Secret.Length -eq 0) { throw 'Empty credential refused' }
    # Use a new, dedicated directory; preserve the user's other confidential files.
    if (Test-Path -LiteralPath $Directory) { throw 'Credential directory already exists; no overwrite' }
    [void][IO.Directory]::CreateDirectory($Directory)
    $taskIdentity = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $taskAcl = [Security.AccessControl.DirectorySecurity]::new()
    $taskAcl.SetAccessRuleProtection($true, $false)
    $taskAcl.SetOwner($taskIdentity)
    foreach ($taskSid in @($taskIdentity, [Security.Principal.SecurityIdentifier]::new('S-1-5-18'))) {
        $taskRule = [Security.AccessControl.FileSystemAccessRule]::new($taskSid, 'FullControl',
            'ContainerInherit, ObjectInherit', 'None', 'Allow')
        $taskAcl.AddAccessRule($taskRule)
    }
    Set-Acl -LiteralPath $Directory -AclObject $taskAcl
    $taskPath = Join-Path $Directory 'zai-api-key.dpapi'
    $taskEncrypted = ConvertFrom-SecureString -SecureString $Secret
    $taskStream = [IO.File]::Open($taskPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $taskBytes = [Text.Encoding]::ASCII.GetBytes($taskEncrypted)
        $taskStream.Write($taskBytes, 0, $taskBytes.Length)
    } finally { $taskStream.Dispose() }
    return $taskPath
}

function Invoke-GlmChild([string]$CredentialPath, [string]$Python, [string]$Script, [string]$DataDirectory) {
    $taskSecure = $null
    $taskProcess = [Diagnostics.Process]::new()
    try {
        $taskSecure = ConvertTo-SecureString ([IO.File]::ReadAllText($CredentialPath))
        if ($taskSecure.Length -eq 0) { throw 'Empty credential refused' }
        $taskStart = $taskProcess.StartInfo
        $taskStart.FileName = $Python
        $taskStart.Arguments = '"{0}" --run' -f $Script
        $taskStart.UseShellExecute = $false
        $taskStart.CreateNoWindow = $true
        $taskStart.RedirectStandardOutput = $true
        $taskStart.RedirectStandardError = $true
        $taskStart.EnvironmentVariables['ZAI_API_KEY'] = [Net.NetworkCredential]::new('', $taskSecure).Password
        $taskStart.EnvironmentVariables['SELECTION_AI_MODE'] = 'glm'
        $taskStart.EnvironmentVariables['SELECTION_AI_ALLOW_SEND'] = 'synthetic-only'
        $taskStart.EnvironmentVariables['SELECTION_AI_TIMEOUT_SECONDS'] = '60'
        $taskStart.EnvironmentVariables['SELECTION_DATA_DIR'] = $DataDirectory
        try { [void]$taskProcess.Start() }
        finally { $taskStart.EnvironmentVariables.Remove('ZAI_API_KEY') }
        # Drain both pipes concurrently. Even unexpected child output is never relayed.
        $taskOutput = $taskProcess.StandardOutput.ReadToEndAsync()
        $taskErrors = $taskProcess.StandardError.ReadToEndAsync()
        $taskProcess.WaitForExit()
        [void]$taskOutput.GetAwaiter().GetResult()
        [void]$taskErrors.GetAwaiter().GetResult()
        return $taskProcess.ExitCode
    } finally {
        if ($taskSecure) { $taskSecure.Dispose() }
        $taskProcess.Dispose()
    }
}

if ($MyInvocation.InvocationName -eq '.') { return }

$taskRoot = Split-Path -Parent $PSScriptRoot
$taskDirectory = 'E:\Confidential\api_key\product-selection-agent'
$taskCredentialPath = Join-Path $taskDirectory 'zai-api-key.dpapi'
$taskDataDirectory = Join-Path $taskRoot 'runtime/task10-first-call-bccf1ec0c5d3'
$taskReceipt = Join-Path $taskDataDirectory 'credential-setup-status.json'
if ($Action -eq 'Status') {
    @{ credential_file_exists=(Test-Path -LiteralPath $taskCredentialPath); will_send=$false } | ConvertTo-Json -Compress
    exit 0
}

$taskState = @{ stage='starting'; credential_saved=$false; worker_exit_code=$null }
$taskCredential = $null
try {
    $taskPython = Join-Path $taskRoot '.venv/Scripts/python.exe'
    $taskHelper = Join-Path $PSScriptRoot 'glm_first_call.py'
    & $taskPython $taskHelper *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Approved candidate unavailable' }
    if (Test-Path -LiteralPath $taskDirectory) { throw 'Existing directory preserved' }
    Add-Type -AssemblyName System.Windows.Forms
    $taskState.stage = 'awaiting_account_conditions'
    $taskState | ConvertTo-Json -Compress | Set-Content -LiteralPath $taskReceipt -Encoding UTF8
    $taskAnswer = [Windows.Forms.MessageBox]::Show(
        'Confirm account conditions: this is a STANDARD MODEL API key (not Coding Plan), with glm-4.7-flash access for non-commercial personal research/testing. The next password dialog saves one encrypted copy locally, then runs ONLY the already approved single synthetic request. No automatic retry.',
        'BigModel setup - account conditions', 'YesNo', 'Question')
    if ($taskAnswer -ne [Windows.Forms.DialogResult]::Yes) {
        $taskState.stage = 'cancelled'
    } else {
        $taskState.stage = 'awaiting_hidden_input'
        $taskState | ConvertTo-Json -Compress | Set-Content -LiteralPath $taskReceipt -Encoding UTF8
        $taskCredential = Get-Credential -UserName 'ZAI_API_KEY - Standard model API' -Message 'Paste your API key into PASSWORD only. Do not change username. The key is not sent to the chat or printed.'
        if ($null -eq $taskCredential) {
            $taskState.stage = 'cancelled'
        } else {
            $taskCredentialPath = Save-GlmCredential -Directory $taskDirectory -Secret $taskCredential.Password
            $taskState.credential_saved = $true
            $taskState.stage = 'running_one_approved_request'
            $taskState | ConvertTo-Json -Compress | Set-Content -LiteralPath $taskReceipt -Encoding UTF8
            $taskState.worker_exit_code = Invoke-GlmChild -CredentialPath $taskCredentialPath -Python $taskPython -Script $taskHelper -DataDirectory $taskDataDirectory
            $taskState.stage = 'finished'
            [void][Windows.Forms.MessageBox]::Show(
                'Encrypted credential saved. The single worker attempt has ended; no retry was started. You may return to Codex for the result.', 'BigModel setup')
        }
    }
} catch {
    $taskState.stage = 'setup_failed'
    # Do not emit the error record from any operation that could involve a credential.
    if ('Windows.Forms.MessageBox' -as [type]) {
        [void][Windows.Forms.MessageBox]::Show('Setup stopped safely. No automatic retry. Existing files are preserved. Return to Codex for the non-secret status.', 'BigModel setup')
    }
} finally {
    if ($taskCredential) { $taskCredential.Password.Dispose() }
    $taskState | ConvertTo-Json -Compress | Set-Content -LiteralPath $taskReceipt -Encoding UTF8
}
