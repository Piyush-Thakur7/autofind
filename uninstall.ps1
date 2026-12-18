param([switch]$RemoveVault)
$ErrorActionPreference = 'Stop'
$Options = @('uninstall')
if ($RemoveVault) { $Options += '--remove-vault' }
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
