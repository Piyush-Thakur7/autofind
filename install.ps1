param(
  [switch]$ForceAntigravity,
  [switch]$ForceClaude,
  [switch]$ForceCodex
)

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$HomeDir = $env:USERPROFILE
$AutofindHome = Join-Path $HomeDir '.autofind'
$VaultDir = Join-Path $AutofindHome 'vault'
$ScriptsDest = Join-Path $AutofindHome 'scripts'

New-Item -ItemType Directory -Force -Path $VaultDir | Out-Null
New-Item -ItemType Directory -Force -Path $ScriptsDest | Out-Null

Copy-Item -Force (Join-Path $RepoRoot 'catalog.json') (Join-Path $AutofindHome 'catalog.json')
Copy-Item -Force (Join-Path $RepoRoot 'scripts\runtime_specs.py') (Join-Path $ScriptsDest 'runtime_specs.py')
Copy-Item -Force (Join-Path $RepoRoot 'scripts\build_index.py') (Join-Path $ScriptsDest 'build_index.py')
Copy-Item -Force (Join-Path $RepoRoot 'scripts\machine_profile.py') (Join-Path $ScriptsDest 'machine_profile.py')
Copy-Item -Force (Join-Path $RepoRoot 'scripts\query_index.py') (Join-Path $ScriptsDest 'query_index.py')
Copy-Item -Force (Join-Path $RepoRoot 'scripts\autofind_cli.py') (Join-Path $ScriptsDest 'autofind_cli.py')

$SkillSrc = Join-Path $RepoRoot '.agents\skills\autofind\SKILL.md'
$RuleSrc = Join-Path $RepoRoot 'rules\autofind-trigger.md'
$CmdSrc = Join-Path $RepoRoot '.claude\commands\autofind.md'

$Installed = @()

# Antigravity global install (~/.gemini/config)
$GeminiConfig = Join-Path $HomeDir '.gemini\config'
if ($ForceAntigravity -or (Test-Path $GeminiConfig)) {
  $AgySkillDir = Join-Path $GeminiConfig 'skills\autofind'
  $AgyRulesDir = Join-Path $GeminiConfig 'rules'
  New-Item -ItemType Directory -Force -Path $AgySkillDir | Out-Null
  New-Item -ItemType Directory -Force -Path $AgyRulesDir | Out-Null
  Copy-Item -Force $SkillSrc (Join-Path $AgySkillDir 'SKILL.md')
  Copy-Item -Force $RuleSrc (Join-Path $AgyRulesDir 'autofind-trigger.md')
  $Installed += 'Antigravity (~/.gemini/config)'
}

# Claude Code global install (~/.claude)
$ClaudeDir = Join-Path $HomeDir '.claude'
if ($ForceClaude -or (Test-Path $ClaudeDir)) {
  $ClaudeSkillDir = Join-Path $ClaudeDir 'skills\autofind'
  $ClaudeCmdDir = Join-Path $ClaudeDir 'commands'
  New-Item -ItemType Directory -Force -Path $ClaudeSkillDir | Out-Null
  New-Item -ItemType Directory -Force -Path $ClaudeCmdDir | Out-Null
  Copy-Item -Force $SkillSrc (Join-Path $ClaudeSkillDir 'SKILL.md')
  Copy-Item -Force $CmdSrc (Join-Path $ClaudeCmdDir 'autofind.md')
  $Installed += 'Claude Code (~/.claude)'
}

# Codex global install (~/.codex and ~/.agents)
$CodexDir = Join-Path $HomeDir '.codex'
$AgentsDir = Join-Path $HomeDir '.agents'
if ($ForceCodex -or (Test-Path $CodexDir) -or (Test-Path $AgentsDir)) {
  if ($ForceCodex -or (Test-Path $CodexDir)) {
    $CodexSkillDir = Join-Path $CodexDir 'skills\autofind'
    New-Item -ItemType Directory -Force -Path $CodexSkillDir | Out-Null
    Copy-Item -Force $SkillSrc (Join-Path $CodexSkillDir 'SKILL.md')
  }
  if ($ForceCodex -or (Test-Path $AgentsDir)) {
    $AgentsSkillDir = Join-Path $AgentsDir 'skills\autofind'
    New-Item -ItemType Directory -Force -Path $AgentsSkillDir | Out-Null
    Copy-Item -Force $SkillSrc (Join-Path $AgentsSkillDir 'SKILL.md')
  }
  $Installed += 'Codex (~/.codex & ~/.agents)'
}

$PythonExe = $null
foreach ($candidate in @('python', 'py')) {
  $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
  if ($cmd) {
    $null = & $cmd.Source --version 2>$null
    if ($LASTEXITCODE -eq 0) {
      $PythonExe = $cmd.Source
      break
    }
  }
}

if ($PythonExe) {
  & $PythonExe (Join-Path $ScriptsDest 'machine_profile.py')
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  & $PythonExe (Join-Path $ScriptsDest 'build_index.py')
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
  Write-Warning 'Working Python 3 interpreter not found on PATH; skipped machine_profile.py and build_index.py.'
}

if ($Installed.Count -eq 0) {
  Write-Host '◈ autofind v1.3.0 — Discover smarter. Execute better.'
  Write-Host 'Installed core files to ~/.autofind/ (no ~/.gemini/config, ~/.claude, ~/.codex, or ~/.agents detected; pass -ForceAntigravity, -ForceClaude, or -ForceCodex).'
  Write-Host 'Built by Piyush Singh (@Piyush-Thakur7)'
} else {
  Write-Host '◈ autofind v1.3.0 — Discover smarter. Execute better.'
  Write-Host ('Installed globally for: ' + ($Installed -join ', '))
  Write-Host 'Run `python "$env:USERPROFILE\.autofind\scripts\autofind_cli.py" doctor` to verify.'
  Write-Host 'Built by Piyush Singh (@Piyush-Thakur7)'
}
