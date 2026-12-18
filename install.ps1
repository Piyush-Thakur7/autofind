param([switch]$ForceAntigravity, [switch]$ForceClaude, [switch]$ForceCodex, [switch]$DryRun)
$ErrorActionPreference = 'Stop'
$Options = @('install')
if ($ForceAntigravity) { $Options += @('--agent', 'antigravity') }
if ($ForceClaude) { $Options += @('--agent', 'claude') }
if ($ForceCodex) { $Options += @('--agent', 'codex') }
if ($DryRun) { $Options += '--dry-run' }
$Entry = Join-Path $PSScriptRoot 'autofind.py'

$PyCmd = $null
foreach ($candidate in @('py', 'python', 'python3')) {
  $cmd = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue
  if ($cmd) {
    $verArgs = if ($candidate -eq 'py') { @('-3', '--version') } else { @('--version') }
    $null = & $cmd.Source @verArgs 2>$null
    if ($LASTEXITCODE -eq 0) {
      $PyCmd = $cmd.Source
      $PyPre = if ($candidate -eq 'py') { @('-3', '-I') } else { @('-I') }
      break
    }
  }
}

if (-not $PyCmd) {
  [Console]::Error.WriteLine('Python 3.10+ interpreter not found on PATH. Install Python 3.10+ from python.org and retry.')
  exit 1
}

& $PyCmd @PyPre $Entry @Options
exit $LASTEXITCODE
