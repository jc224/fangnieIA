<#
Export or import the Claude Code history of this project (PowerShell 5.1+, no dependency).

  .\scripts\claude-history.ps1 -Action Export -Zip C:\cle\claude-history.zip
  .\scripts\claude-history.ps1 -Action Import -Zip D:\claude-history.zip

The zip contains conversations and memory: it may hold secrets. Never commit it.
Import refuses to touch an existing history folder unless -Force, which first
renames the existing folder to <name>.bak-<date>.
#>
param(
    [Parameter(Mandatory)][ValidateSet('Export', 'Import')][string]$Action,
    [Parameter(Mandatory)][string]$Zip,
    [string]$Project = (Split-Path -Parent $PSScriptRoot),
    [string]$ClaudeDir = (Join-Path $HOME '.claude'),
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

# Claude Code names the folder after the project path, every non-alphanumeric character becoming "-".
$projectPath = (Resolve-Path -LiteralPath $Project).Path.TrimEnd('\')
$name = $projectPath -replace '[^a-zA-Z0-9]', '-'
if ($projectPath -match '^[A-Za-z]:') { $name = $name.Substring(0, 1).ToLower() + $name.Substring(1) }  # observed: "c--Users-..."
$folder = Join-Path (Join-Path $ClaudeDir 'projects') $name

if ($Action -eq 'Export') {
    if (-not (Test-Path -LiteralPath $folder)) { throw "History folder not found: $folder" }
    if ((Test-Path -LiteralPath $Zip) -and -not $Force) { throw "$Zip exists, use -Force to replace it." }
    Compress-Archive -Path (Join-Path $folder '*') -DestinationPath $Zip -Force
    Write-Host "Exported $folder -> $Zip"
    Write-Warning 'The archive may contain secrets: transfer it privately and never commit it.'
    return
}

if (-not (Test-Path -LiteralPath $Zip)) { throw "Archive not found: $Zip" }
if (Test-Path -LiteralPath $folder) {
    if (-not $Force) { throw "History folder already exists: $folder (use -Force to back it up and replace it)." }
    $backup = "$folder.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Rename-Item -LiteralPath $folder -NewName (Split-Path -Leaf $backup)
    Write-Host "Existing folder saved as $backup"
}
New-Item -ItemType Directory -Path $folder | Out-Null
Expand-Archive -LiteralPath $Zip -DestinationPath $folder
Write-Host "Imported $Zip -> $folder"
Write-Host 'Open the project in Claude Code, then run: claude --resume'
