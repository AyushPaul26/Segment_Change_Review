param(
    [string]$StatePath = '.segment-review/lab/bootstrap.json',
    [string]$Flagsmith = 'flagsmith'
)
$ErrorActionPreference = 'Stop'
$labOrigin = 'http://127.0.0.1:38080'
$state = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
if ($state.api_origin -ne $labOrigin -or -not $state.management_key) {
    throw 'Use a local state file from this disposable lab.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$fixturePath = Join-Path $projectRoot 'examples/invoice-review'
$stateDirectory = Split-Path -Parent (Resolve-Path -LiteralPath $StatePath).Path
$sourceIntent = Get-Content -LiteralPath (Join-Path $fixturePath 'intent.json') -Raw | ConvertFrom-Json
$generatedIntent = Get-Content -LiteralPath (Join-Path $fixturePath 'generated-intent.json') -Raw | ConvertFrom-Json
$staging = @($state.environments | Where-Object alias -eq 'lab-staging')
$protected = @($state.environments | Where-Object alias -eq 'lab-protected')
if ($staging.Count -ne 1 -or $protected.Count -ne 1 -or $state.environments.Count -ne 2) {
    throw 'The lab must contain exactly the staging and protected demo environments.'
}
$baseFlags = @('--no-input', '--yes', '--api-url', $labOrigin, '--project', [string]$state.project_id, '--json')

function Invoke-LabCli {
    param([string[]]$CommandArguments)
    $cliOutput = & $Flagsmith @baseFlags @CommandArguments 2> (Join-Path $stateDirectory 'seed-cli.stderr')
    if ($LASTEXITCODE -ne 0) {
        throw "Flagsmith lab command failed. See seed-cli.stderr in the ignored lab state folder."
    }
    if ($cliOutput) {
        $cliOutput | Out-String | ConvertFrom-Json
    }
}

$priorCredential = $env:FLAGSMITH_API_KEY_127_0_0_1_38080
try {
    $env:FLAGSMITH_API_KEY_127_0_0_1_38080 = $state.management_key
    $target = Invoke-LabCli @('project', 'get', [string]$state.project_id)
    if ($target.name -ne 'Segment Change Review Lab') {
        throw 'This operator tool seeds only the disposable Segment Change Review Lab project.'
    }
    $features = @(Invoke-LabCli @('feature', 'list'))
    foreach ($featureName in @('invoice_preview', 'bulk_export_ui')) {
        if ($featureName -notin $features.name) {
            Invoke-LabCli @('feature', 'create', $featureName) | Out-Null
        }
    }
    $invoice = Invoke-LabCli @('feature', 'get', 'invoice_preview')
    $export = Invoke-LabCli @('feature', 'get', 'bulk_export_ui')
    $sharedRules = Join-Path $stateDirectory 'shared-baseline.json'
    $narrowRules = Join-Path $stateDirectory 'narrow-baseline.json'
    $holdbackRules = Join-Path $stateDirectory 'holdback-rule.json'
    '{"type":"ALL","conditions":[{"property":"plan","operator":"IN","value":["paid"]}],"rules":[]}' |
        Set-Content -LiteralPath $sharedRules -Encoding utf8
    '{"type":"ALL","conditions":[{"property":"plan","operator":"IN","value":["placeholder"]}],"rules":[]}' |
        Set-Content -LiteralPath $narrowRules -Encoding utf8
    '{"type":"ALL","conditions":[{"property":"plan","operator":"EQUAL","value":"trial"},{"property":"region","operator":"EQUAL","value":"US"}],"rules":[]}' |
        Set-Content -LiteralPath $holdbackRules -Encoding utf8

    $segments = @(Invoke-LabCli @('segment', 'list', '--include-feature-specific'))
    $shared = @($segments | Where-Object name -eq 'early_access')
    if ($shared.Count -eq 0) {
        $shared = @(Invoke-LabCli @('segment', 'create', 'early_access', '--rules', "@$sharedRules"))
    } elseif ($shared.Count -eq 1 -and -not $shared[0].feature) {
        $shared = @(Invoke-LabCli @('segment', 'update', [string]$shared[0].id, '--rules', "@$sharedRules"))
    }
    $narrow = @($segments | Where-Object name -eq 'invoice_preview_trial')
    if ($narrow.Count -eq 0) {
        $narrow = @(Invoke-LabCli @('segment', 'create', 'invoice_preview_trial', '--feature', 'invoice_preview', '--rules', "@$narrowRules"))
    } elseif ($narrow.Count -eq 1 -and $narrow[0].feature -eq $invoice.id) {
        $narrow = @(Invoke-LabCli @('segment', 'update', [string]$narrow[0].id, '--rules', "@$narrowRules"))
    }
    $holdback = @($segments | Where-Object name -eq 'us_trial_export_holdback')
    if ($holdback.Count -eq 0) {
        $holdback = @(Invoke-LabCli @('segment', 'create', 'us_trial_export_holdback', '--feature', 'bulk_export_ui', '--rules', "@$holdbackRules"))
    } elseif ($holdback.Count -eq 1 -and $holdback[0].feature -eq $export.id) {
        $holdback = @(Invoke-LabCli @('segment', 'update', [string]$holdback[0].id, '--rules', "@$holdbackRules"))
    }
    if ($shared.Count -ne 1 -or $shared[0].feature -or $narrow.Count -ne 1 -or $narrow[0].feature -ne $invoice.id -or
        $holdback.Count -ne 1 -or $holdback[0].feature -ne $export.id) {
        throw 'Existing demo segment scope differs from the requested fixture.'
    }

    Invoke-LabCli @('--environment', $staging[0].key, 'flag', 'update', 'invoice_preview', '--segment', [string]$shared[0].id, '--enable') | Out-Null
    Invoke-LabCli @('--environment', $protected[0].key, 'flag', 'update', 'bulk_export_ui', '--segment', [string]$shared[0].id, '--enable') | Out-Null
    Invoke-LabCli @('--environment', $staging[0].key, 'flag', 'update', 'invoice_preview', '--segment', [string]$narrow[0].id, '--enable') | Out-Null
    Invoke-LabCli @('--environment', $protected[0].key, 'flag', 'update', 'bulk_export_ui', '--segment', [string]$holdback[0].id, '--disable') | Out-Null
    Invoke-LabCli @('--environment', $protected[0].key, 'flag', 'reorder', 'bulk_export_ui', [string]$holdback[0].id, [string]$shared[0].id) | Out-Null

    foreach ($ruleFile in @($sourceIntent.primary.rule_file, $sourceIntent.alternative.rule_file)) {
        Copy-Item -LiteralPath (Join-Path $fixturePath $ruleFile) -Destination $stateDirectory
    }
    $intents = @{'intent.json' = $sourceIntent; 'generated-intent.json' = $generatedIntent}
    foreach ($fileName in $intents.Keys) {
        $intent = $intents[$fileName]
        $intent.project_id = $state.project_id
        $intent.environments = @($state.environments | Select-Object id,alias)
        $intent.primary.segment_id = $shared[0].id
        $intent.alternative.segment_id = $narrow[0].id
        $intent | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $stateDirectory $fileName) -Encoding utf8
    }
    Write-Output "Seeded the disposable Flagsmith lab. Use generated-intent.json in $stateDirectory."
} finally {
    $env:FLAGSMITH_API_KEY_127_0_0_1_38080 = $priorCredential
}
