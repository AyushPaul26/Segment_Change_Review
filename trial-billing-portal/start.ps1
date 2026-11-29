$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Set up the portal Python environment using README.md.'
}

$repository = Split-Path -Parent $PSScriptRoot
$statePath = Join-Path $repository '.segment-review/lab/bootstrap.json'
if (-not (Test-Path -LiteralPath $statePath -PathType Leaf)) {
    throw 'Start and seed the disposable Flagsmith lab using lab/README.md.'
}

$lab = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
$staging = @($lab.environments | Where-Object alias -eq 'lab-staging')
$protected = @($lab.environments | Where-Object alias -eq 'lab-protected')
if ($lab.api_origin -ne 'http://127.0.0.1:38080' -or $staging.Count -ne 1 -or $protected.Count -ne 1 -or -not $staging[0].key -or -not $protected[0].key) {
    throw 'Use the seeded localhost lab with lab-staging and lab-protected environments.'
}

$previousStaging = $env:BILLING_STAGING_KEY
$previousProtected = $env:BILLING_PROTECTED_KEY
try {
    $env:BILLING_STAGING_KEY = $staging[0].key
    $env:BILLING_PROTECTED_KEY = $protected[0].key
    & $python (Join-Path $PSScriptRoot 'app.py')
    $portalExit = $LASTEXITCODE
} finally {
    $env:BILLING_STAGING_KEY = $previousStaging
    $env:BILLING_PROTECTED_KEY = $previousProtected
}
exit $portalExit
