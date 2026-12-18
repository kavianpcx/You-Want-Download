param(
  [Parameter(Mandatory)][string]$Executable,
  [Parameter(Mandatory)][scriptblock]$Run
)

# Hosted disposable runner only. Preserve every pre-existing process even
# when its image is the same QA copy. A detached native Import process may
# survive Python's parent-only teardown and intercept a later test launch.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
  throw 'Native QA process isolation is reserved for a disposable GitHub-hosted runner.'
}
$exact = (Resolve-Path -LiteralPath $Executable).ProviderPath
function Get-ExactQaProcess {
  Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($exact)) -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and [string]::Equals($_.Path, $exact, [StringComparison]::OrdinalIgnoreCase) }
}
function Get-Identity($Process) {
  "$($Process.Id):$($Process.StartTime.ToUniversalTime().Ticks)"
}
$baseline = @(Get-ExactQaProcess | ForEach-Object { Get-Identity $_ })
try {
  & $Run
  if ($LASTEXITCODE -ne 0) { throw "Native acceptance command failed ($LASTEXITCODE)." }
}
finally {
  $stopped = 0
  for ($i = 0; $i -lt 3; $i++) {
    $left = @(Get-ExactQaProcess | Where-Object { (Get-Identity $_) -notin $baseline })
    if ($left.Count -eq 0) { break }
    foreach ($process in $left) {
      if (!$process.HasExited) { Stop-Process -InputObject $process -Force -ErrorAction SilentlyContinue }
      try { [void]$process.WaitForExit(2000) } catch [InvalidOperationException] {}
      $stopped++
    }
  }
  $remaining = @(Get-ExactQaProcess | Where-Object { (Get-Identity $_) -notin $baseline })
  Write-Host "Detached exact QA processes after teardown: stopped=$stopped remaining=$($remaining.Count)"
  if ($remaining.Count) { throw 'A process from this isolated QA invocation is still running.' }
}
