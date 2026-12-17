# Invoke inside the factored Windows release build job, before uploading
# its candidate artifact, or in a same-run job consuming that artifact.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Artifacts,
    [Parameter(Mandatory = $true)][string]$CandidateSha,
    [string]$BuildRun = $env:GITHUB_RUN_ID,
    [Parameter(Mandatory = $true)][string]$CandidateVersion,
    [Parameter(Mandatory = $true)][string]$Out
)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Disposable hosted Windows CI only' }
if ($CandidateSha -notmatch '^[a-f0-9]{40}$') { throw 'Require full candidate commit' }
if ($BuildRun -notmatch '^[0-9]+$') { throw 'Require the source package run ID' }
git merge-base --is-ancestor $CandidateSha HEAD
if ($LASTEXITCODE -ne 0) { throw 'This checkout is not based on the production candidate' }
$permitted = @(
    '.github/workflows/windows-0537-distribution.yml',
    'internal/updater/platform_windows_test.go',
    'internal/updater/rc_windows_test.go',
    'tests/windows_rc_install.py',
    'tests/windows_rc_public_updater.py',
    'tests/windows_rc_release_gate.ps1'
)
$changed = @(git diff --name-only $CandidateSha HEAD)
if ($LASTEXITCODE -ne 0 -or @($changed | Where-Object { $_ -notin $permitted }).Count -ne 0) {
    throw 'The verification checkout differs from the production candidate beyond the exact QA files'
}
$cfg = Get-Content wails.json -Raw | ConvertFrom-Json
if ($cfg.info.productVersion -ne $CandidateVersion -or [version]$CandidateVersion -le [version]'0.5.36') {
    throw 'Candidate version must be the version embedded by this repository, newer than v0.5.36'
}
$baseSha = 'be49f8e65080e5fcfbdb7fc69bf0184b1e7dc020371d189a160114af15c1858b'
$baseName = 'You-Want-Download-0.5.36-x64-Setup.exe'
$baseline = Join-Path $env:RUNNER_TEMP $baseName
Invoke-WebRequest -Uri "https://github.com/kavianpcx/You-Want-Download/releases/download/v0.5.36/$baseName" -OutFile $baseline
if ((Get-FileHash $baseline -Algorithm SHA256).Hash.ToLowerInvariant() -ne $baseSha) { throw 'Official v0.5.36 Setup SHA-256 mismatch' }
$dest = (New-Item $Out -ItemType Directory -Force).FullName
$candidate = (Resolve-Path (Join-Path $Artifacts "You-Want-Download-$CandidateVersion-x64-Setup.exe")).Path
$portable = (Resolve-Path (Join-Path $Artifacts "You-Want-Download-$CandidateVersion-Portable.exe")).Path
$before = @($candidate,$portable) | ForEach-Object {
    [ordered]@{name=(Split-Path $_ -Leaf);bytes=(Get-Item $_).Length;sha256=(Get-FileHash $_ -Algorithm SHA256).Hash.ToLowerInvariant()}
}
$env:YWD_RELEASE_TESTED_SHA = $CandidateSha
$env:YWD_RELEASE_BUILD_RUN = $BuildRun
$receipt = [ordered]@{
    candidate=$CandidateSha; buildRun=$BuildRun; verificationRun=$env:GITHUB_RUN_ID; version=$CandidateVersion
    baselineSetup=$baseName; baselineSetupSha256=$baseSha; files=$before
    checks=[ordered]@{}
    scope='Real packaged NSIS install with published v0.5.36 predecessor; isolated real updater transport and helper. Public stable-channel installation cannot be verified before publication.'
}
try {
    python -u tests/windows_rc_install.py --candidate $candidate --baseline $baseline --baseline-sha256 $baseSha --portable $portable --candidate-version $CandidateVersion --expect-candidate-ahead --out (Join-Path $dest 'install')
    if ($LASTEXITCODE -ne 0) { throw 'Exact installation/upgrade/profile/native handoff gate failed' }
    $receipt.checks['installerAndPersistence'] = 'pass'
    $env:YWD_RC_UPDATER_INSTALLER = $candidate
    $env:YWD_RC_UPDATER_EXE = $portable
    $env:YWD_RC_UPDATER_VERSION = "v$CandidateVersion"
    $env:YWD_RC_UPDATER_BASELINE = $baseline
    go test ./internal/updater -v -count=1 -timeout 4m 2>&1 | Tee-Object -FilePath (Join-Path $dest 'controlled-updater.log')
    if ($LASTEXITCODE -ne 0) { throw 'Controlled manifest/checksum/NSIS installation/relaunch gate failed' }
    $receipt.checks['verifiedUpdaterAndTamperRejection'] = 'pass'
    $afterHashes = @($candidate,$portable) | ForEach-Object { (Get-FileHash $_ -Algorithm SHA256).Hash.ToLowerInvariant() }
    if ($afterHashes[0] -ne $before[0].sha256 -or $afterHashes[1] -ne $before[1].sha256) {
        throw 'Verified archived release assets were modified'
    }
    $receipt.checks['artifactIntegrity'] = 'pass'
    $receipt.passed = $true
} catch {
    $receipt.passed = $false
    $receipt.error = $_.Exception.Message
    throw
} finally {
    $receipt | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $dest 'verified-windows-distribution.json') -Encoding utf8NoBOM
}
