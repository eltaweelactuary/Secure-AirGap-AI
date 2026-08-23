<#
Fetches a Gemini API key from AWS Secrets Manager into a local Docker secret file.
The output folder is ignored by Git. This script never writes a secret to the console.

Accepted AWS secret formats:
  1. Plain secret string containing only the Gemini API key.
  2. JSON object containing { "gemini_api_key": "..." }.

Prerequisites:
  - AWS CLI installed and authenticated with least-privilege permission:
    secretsmanager:GetSecretValue on the chosen secret ARN/name.
  - Docker Desktop installed for the subsequent docker compose command.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$SecretId,

    [string]$Region = $env:AWS_REGION
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$secretDirectory = Join-Path $root ".secrets"
$outputPath = Join-Path $secretDirectory "gemini_api_key"

if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
    throw "AWS CLI was not found. Install it and authenticate before running this script."
}

$awsArgs = @("secretsmanager", "get-secret-value", "--secret-id", $SecretId, "--query", "SecretString", "--output", "text")
if ($Region) { $awsArgs += @("--region", $Region) }
$secretString = (& aws @awsArgs).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($secretString)) {
    throw "AWS Secrets Manager did not return a usable secret."
}

try {
    $parsed = $secretString | ConvertFrom-Json
    $apiKey = if ($null -ne $parsed.gemini_api_key) { [string]$parsed.gemini_api_key } else { $secretString }
} catch {
    $apiKey = $secretString
}

if ([string]::IsNullOrWhiteSpace($apiKey)) {
    throw "The secret does not contain a Gemini API key."
}

New-Item -ItemType Directory -Force -Path $secretDirectory | Out-Null
[System.IO.File]::WriteAllText($outputPath, $apiKey.Trim() + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))
Write-Host "Docker secret file created at .secrets/gemini_api_key (value was not displayed)."
