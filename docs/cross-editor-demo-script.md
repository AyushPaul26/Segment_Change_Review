# Segment Change Review cross-editor demo

**Target length** 2 minutes 50 seconds. Start in Codex, then open the same project in Antigravity. Use the real app, prompts, and reports for the footage.

## The billing project

Open **Trial Billing Portal**, the one-page Flask app in `trial-billing-portal`. It shows a U.S. or Canadian trial profile and two labeled views for the seeded Flagsmith lab. [Portal source and setup](../trial-billing-portal/README.md)

| View | What the app checks in Flagsmith |
| --- | --- |
| Staging | `invoice_preview` controls whether the invoice preview appears. |
| Protected lab | `bulk_export_ui` controls whether the bulk export button is visible. |

Open `http://127.0.0.1:5001/`. In `app.py`, show the call to `get_identity_flags` with `plan=trial` and the selected `region`, then the `is_feature_enabled` check. The portal reads the seeded lab through the Flagsmith Python SDK. [App code](../trial-billing-portal/app.py)

Use **Segment Change Review after wiring the flag into the app, before editing the shared audience rule**. The release request is to let trial users preview invoices in staging. One proposal adds trials to `early_access`, the rule also used by protected bulk export. The second proposal changes the invoice-only rule. The skill checks both proposals and saves its findings so you can decide which one to take forward.

## Prepare both editors

1. Start the disposable Flagsmith lab and the portal before filming. Use `start.ps1` in `trial-billing-portal` to load the local SDK keys and start Flask. Keep the bootstrap file and all credentials out of the recording. [Lab setup](../lab/README.md#start-and-seed) · [Portal setup](../trial-billing-portal/README.md#start-the-portal)
2. Film this install command from the repository root. It installs one copy in `.agents/skills/segment-change-review`, which both clients use. Open **`trial-billing-portal`** in each editor and start a fresh chat. [Installer and supported clients](../README.md#use-the-skill-in-your-coding-agent)

~~~powershell
python scripts/install_skill.py --project trial-billing-portal --agent antigravity
~~~

## Prompts to record

In Codex, invoke `$segment-change-review` and use this prompt.

> Review the proposal to enable invoice preview for trial accounts in staging. Use `examples/invoice-review/generated-intent.json` and `examples/invoice-review/generated-capture.json`. Use `.venv/Scripts/python.exe` to run the installed reviewer. Generate test profiles, find any unintended changes, and verify the invoice-only alternative. Save the reports under `.segment-review/codex-demo`. Show both verdicts and the exact profile behind any unexpected change.

In Antigravity, select `/segment-change-review` in a fresh chat. Use the same prompt with `.segment-review/antigravity-demo` as the output directory. Show the fresh reviewer run and open its Markdown report.

For the live Flagsmith clip, prepare the following in the installer shell while it is still in the Segment Change Review repository and the recording is paused. Use the pinned CLI v2.0.0 from your `PATH` or the local CLI download. [Lab's read-only review setup](../lab/README.md#run-the-read-only-review)

~~~powershell
$portal = (Resolve-Path -LiteralPath 'trial-billing-portal').Path
$liveIntent = (Resolve-Path -LiteralPath '.segment-review/lab/generated-intent.json').Path
$cli = Get-Command flagsmith -ErrorAction SilentlyContinue
$flagsmith = if ($cli) { $cli.Source } else { (Resolve-Path '.build-cache/flagsmith-v2.0.0/flagsmith.exe').Path }
$lab = Get-Content -LiteralPath '.segment-review/lab/bootstrap.json' -Raw | ConvertFrom-Json
$previousLabKey = $env:FLAGSMITH_API_KEY_127_0_0_1_38080
$env:FLAGSMITH_API_KEY_127_0_0_1_38080 = $lab.management_key
Set-Location -LiteralPath $portal
~~~

Record this command and its real output. Restore the temporary shell credential after filming with `$env:FLAGSMITH_API_KEY_127_0_0_1_38080 = $previousLabKey`.

~~~powershell
& $flagsmith --version
& '.venv/Scripts/python.exe' '.agents/skills/segment-change-review/scripts/review.py' `
    --intent $liveIntent --live --flagsmith $flagsmith --output-dir '.segment-review/live-demo'
~~~

The fixture replays use the same captured settings in both editors. The live run reads the seeded lab through the CLI. The expected fixture output includes the following lines. Exit code 1 means the reviewer blocked the shared proposal.

~~~text
Profile coverage: 7 generated, 1 supplied across plan, region
Shared rule: BLOCK - 1 unexpected change(s) and 0 missing required change(s).
  Witness: lab-protected / bulk_export_ui / generated-003: OFF -> ON
  Generated profile: plan=trial, region=CA
Narrower alternative: PASS - All required changes occurred within the allowed scope for the tested profiles.
~~~

## Footage and narration

| Time | What to film | What to say |
| --- | --- | --- |
| 0:00–0:22 | Open Trial Billing Portal. Select the U.S. trial profile, then show the `invoice_preview` check in the app's code and the two lab flags. | “I’m building a billing page. I want trial accounts to preview their invoices in staging, our test environment. The invoice flag shares an audience rule, called a segment, with bulk export in our protected lab.” |
| 0:22–0:40 | Run the installer in a real terminal. Show the shared `.agents/skills` folder under `trial-billing-portal`. | “Before I change that rule, I install Segment Change Review in the billing project. Codex and Antigravity can both use this copy.” |
| 0:40–1:22 | Paste the Codex prompt. Cut out wait time. Hold on `7 generated, 1 supplied`, `BLOCK`, and the Canadian profile's exact `OFF -> ON` line. | “I ask Codex to review the shared rule. Our U.S. trial account looks safe because a higher-priority rule keeps export off for it. The skill generates seven more test profiles. Here’s the surprise. The Canadian trial account would see bulk export in the protected lab. The skill blocks that proposal.” |
| 1:22–1:46 | Switch to Antigravity. Open the same project folder and show the same `app.py` and proposal files. Start the second review. | “Now I open the same billing project in Antigravity. I give it the same proposal and test data and run the skill again.” |
| 1:46–2:18 | Show the new run, then open `.segment-review/antigravity-demo/review.md`. Zoom in on both staging invoice changes and the invoice-only `PASS`. | “The second run finds the same Canadian case. It checks the invoice-only fix on all eight profiles. Both trial regions would get invoice preview in staging, and protected export stays off. The report records the exact case so a teammate can replay it.” |
| 2:18–2:38 | Show the real `--live` lab review command and its result. Label `segment get`, `flag list --segment`, and `environment document` as reads performed by the reviewer. | “For a live review, the Flagsmith command-line tool reads the current rules, the flags connected to them, and the environment settings. The Flagsmith Python library previews the proposed changes locally.” |
| 2:38–2:50 | End on the saved report and the release decision. | “My next step is to propose the verified invoice-only rule. I can share the report with the team from the editor I already use.” |

## Check the recording

- Rehearse with both clients so the skill appears in each. Show two real agent sessions and two separately saved reports from the same project. Keep the Canadian witness and the two staging changes legible in the final cut.
- Record the relevant windows and cut waits or dependency installation. Add the female voiceover and captions after reviewing the real footage and results.
- For the submission's demo token count, save the usage from the actual recorded Codex run. If you use `codex exec --json`, read `turn.completed` from the saved event stream. Label any use of the **25.7%** figure as the earlier paired Codex benchmark on the synthetic fixture. [Benchmark method](../benchmarks/README.md)
