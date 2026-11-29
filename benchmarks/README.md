# Codex comparison

Both runs get the same [prompt](prompt.txt), pinned Python SDK and synthetic invoice fixture. Start each run in a fresh temporary directory outside the project, containing a copy of `examples/`. In the skill run, also copy `skills/segment-change-review/` to `.agents/skills/segment-change-review/`. Use the same Codex CLI, model, reasoning effort and approval settings for both runs.

From the repository root in PowerShell, set `SEGMENT_REVIEW_PYTHON` to the Python executable with the SDK installed and set `$trial` to the prepared directory. Save the JSON event stream for each run.

~~~powershell
$env:SEGMENT_REVIEW_PYTHON = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
Get-Content -LiteralPath 'benchmarks/prompt.txt' -Raw |
  codex exec --model gpt-6.2-sol --ignore-user-config --ephemeral --skip-git-repo-check `
    --approve-for-me -c 'model_reasoning_effort="low"' --json --cd $trial - > (Join-Path $trial 'events.jsonl')
~~~

Check both reports exist and give the required verdicts. The shared edit must be `BLOCK` because `trial-ca` would gain `bulk_export_ui` in `lab-protected`. The narrower edit must be `PASS` with only the intended staging change. Inspect the command events to confirm independent baseline execution and use of the packaged reviewer in the skill run. Count shell calls from `command_execution` items and read input, cached input and output tokens from the `turn.completed` event. Measure elapsed time around each CLI invocation.

The token totals include the Codex harness, tool responses and cached context. A single pair measures one synthetic task. Reports and raw run logs stay in ignored workspace folders.

## Measured run for the original fixture

Codex CLI `0.171.0-alpha.13.2`, `gpt-6.2-sol`, low reasoning effort, same synthetic fixture and pinned SDK. Both runs produced both reports, gave the correct verdicts and found the protected export change.

| Metric | Baseline | Skill |
| --- | ---: | ---: |
| Correct and complete on the fixture | 1/1 | 1/1 |
| Input tokens, including cached input | 208,193 | 142,900 |
| Cached input tokens | 175,872 | 126,592 |
| Output tokens | 2,169 | 546 |
| Shell calls | 6 | 4 |
| Elapsed wall time | 88.1 s | 42.1 s |

The skill used 31% fewer input tokens in this pair. The baseline built its own offline evaluation and the skill invoked the packaged reviewer once. An earlier baseline found the project's skill in a parent directory and was excluded. These measurements use isolated directories and synthetic data.

## Generated profile discovery

The [generated fixture](../examples/invoice-review/generated-intent.json) supplies a U.S. trial account and declares eight plan and region combinations. The [regression tests](../tests/test_generated_review.py) compare the supplied profile alone with the generated set under the same Flagsmith configuration.

| Review | Profiles checked | Shared rule | Invoice-only rule |
| --- | ---: | --- | --- |
| U.S. trial only | 1 | `PASS` for that profile | `PASS` for that profile |
| Generated audience | 8 | `BLOCK` on the Canadian trial case | `PASS` for both U.S. and Canadian trials |
