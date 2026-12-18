param(
  [switch]$RemoveVault
)

$ErrorActionPreference = 'Stop'
$HomeDir = $env:USERPROFILE

$Targets = @(
  (Join-Path $HomeDir '.gemini\config\skills\autofind'),
  (Join-Path $HomeDir '.gemini\config\rules\autofind-trigger.md'),
  (Join-Path $HomeDir '.claude\skills\autofind'),
  (Join-Path $HomeDir '.claude\commands\autofind.md'),
  (Join-Path $HomeDir '.codex\skills\autofind'),
  (Join-Path $HomeDir '.agents\skills\autofind')
)

foreach ($Target in $Targets) {
  if (Test-Path $Target) {
    Remove-Item -Recurse -Force $Target
    Write-Host "Removed $Target"
  }
}

$AutofindHome = Join-Path $HomeDir '.autofind'
if ($RemoveVault -and (Test-Path $AutofindHome)) {
  Remove-Item -Recurse -Force $AutofindHome
  Write-Host "Removed $AutofindHome"
} elseif (Test-Path $AutofindHome) {
  Write-Host "Kept $AutofindHome (pass -RemoveVault to remove vault and local index)."
}
