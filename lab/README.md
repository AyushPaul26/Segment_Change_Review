# Disposable Flagsmith lab

This lab reproduces the shared-segment review with real Flagsmith reads. It uses Flagsmith 2.295.2, CLI 2.0.0 and the Python packages pinned in the repository. Compose exposes the demo at `http://127.0.0.1:38080/`. The project, profiles and database are synthetic.

## Start and seed

From the repository root, use a Docker Engine with Compose available and install the [Python dependencies](../README.md#try-the-synthetic-review) and [Flagsmith CLI](https://docs.flagsmith.com/integrating-with-flagsmith/CLI). Run the following in PowerShell.

~~~powershell
docker compose -f lab/compose.yaml up -d
Invoke-WebRequest -Uri 'http://127.0.0.1:38080/' -TimeoutSec 10 | Select-Object StatusCode
~~~

Wait for the dashboard to return HTTP 200. Bootstrap a fresh lab and seed the flags and segments through the CLI. The seed puts `us_trial_export_holdback` ahead of `early_access` for protected bulk export. The bootstrap step creates a local operator and management credential and stores them in the ignored lab state directory. [CLI override ordering](https://flagsmith.github.io/flagsmith-cli/flag/reorder/)

~~~powershell
$labState = '.segment-review/lab'
New-Item -ItemType Directory -Force -Path $labState | Out-Null
$seedOutput = Get-Content -LiteralPath 'lab/bootstrap.py' -Raw |
  docker compose -f lab/compose.yaml exec -T flagsmith python manage.py shell -c 'import sys; exec(sys.stdin.read())'
if ($LASTEXITCODE -ne 0) { throw 'Lab bootstrap failed.' }
$seedMarker = $seedOutput | Where-Object { $_ -like 'LAB_BOOTSTRAP_JSON=*' } | Select-Object -Last 1
if (-not $seedMarker) { throw 'No lab state was returned.' }
($seedMarker -replace '^LAB_BOOTSTRAP_JSON=', '') | Set-Content -LiteralPath "$labState/bootstrap.json" -Encoding utf8
$flagsmith = (Get-Command flagsmith).Source
.\lab\seed.ps1 -StatePath "$labState/bootstrap.json" -Flagsmith $flagsmith
~~~

Keep `bootstrap.json` private. The seed writes `generated-intent.json` for the generated-profile review and `intent.json` for the original four-profile review. Both contain lab project, segment and environment IDs. `lab-protected` is a second demo environment that stands in for production.

## Run the read-only review

~~~powershell
$labAuth = Get-Content -LiteralPath '.segment-review/lab/bootstrap.json' -Raw | ConvertFrom-Json
$previousLabKey = $env:FLAGSMITH_API_KEY_127_0_0_1_38080
try {
    $env:FLAGSMITH_API_KEY_127_0_0_1_38080 = $labAuth.management_key
    .\.venv\Scripts\python.exe skills/segment-change-review/scripts/review.py `
        --intent .segment-review/lab/generated-intent.json --live --flagsmith $flagsmith --output-dir .segment-review/generated-live
} finally {
    $env:FLAGSMITH_API_KEY_127_0_0_1_38080 = $previousLabKey
}
~~~

The expected exit code is 1 because the shared edit is blocked. The live report in `.segment-review/generated-live/review.md` gives `BLOCK` for `early_access` and `PASS` for the tested invoice-only alternative. The generated Canadian trial profile would gain `bulk_export_ui` in `lab-protected`. The supplied U.S. trial profile stays off there because the holdback has priority.

## Check the CLI against offline SDK results

~~~powershell
$generatedIntent = '.segment-review/lab/generated-intent.json'
.\.venv\Scripts\python.exe lab/verify.py --phase baseline --intent $generatedIntent --flagsmith $flagsmith --output .segment-review/lab/generated-parity-baseline.json
~~~

For each generated phase, `verify.py` compares two flags in two environments for eight synthetic profiles. The live CLI, offline SDK and expected Boolean outcomes matched on all 32 rows in each phase, including after restoring the baseline. The original intent still supports a four-profile check.

To repeat the candidate checks, edit the named segment as a lab operator, run the matching phase below, and restore that segment before advancing. The original `early_access` includes only `paid` and its candidate includes `paid` and `trial`. The original `invoice_preview_trial` includes only `placeholder` and its candidate includes only `trial`. Verify baseline again after restoring.

~~~powershell
.\.venv\Scripts\python.exe lab/verify.py --phase shared --intent $generatedIntent --flagsmith $flagsmith --output .segment-review/lab/generated-parity-shared.json
.\.venv\Scripts\python.exe lab/verify.py --phase alternative --intent $generatedIntent --flagsmith $flagsmith --output .segment-review/lab/generated-parity-alternative.json
.\.venv\Scripts\python.exe lab/verify.py --phase baseline --intent $generatedIntent --flagsmith $flagsmith --output .segment-review/lab/generated-parity-restored.json
~~~

Use `docker compose -f lab/compose.yaml stop` to stop the demo and preserve its database.
