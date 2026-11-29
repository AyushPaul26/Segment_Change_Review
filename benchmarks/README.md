# Codex comparison

## Generated-profile benchmark

The skill used **25.7% fewer input tokens** in one paired offline run. Both arms used `gpt-6.2-sol`, low reasoning effort, the same pinned Flagsmith SDK, and the same synthetic invoice fixture. The skill arm ran first. [Exact prompt](generated-prompt.txt) · [Sanitized run results](generated-results.json)

| Recorded metric | Baseline | With skill |
| --- | ---: | ---: |
| Input tokens, including cached input | 210,245 | 156,131 |
| Cached input tokens | 183,680 | 135,552 |
| Uncached input tokens | 26,565 | 20,579 |
| Output tokens | 2,417 | 593 |
| Completed shell calls | 6 | 4 |
| Elapsed wall time | 79.9 s | 38.6 s |
| Profiles checked | 8 | 8 |
| Shared rule / invoice-only alternative | `BLOCK` / `PASS` | `BLOCK` / `PASS` |

Both arms saved Markdown and JSON reports and identified the protected bulk export change for a synthetic Canadian trial. The baseline evaluated the fixture with the SDK, and the skill arm invoked the bundled reviewer. Token and shell call counts come from the recorded Codex event streams. The wall times cover the Codex process invocation through exit. The **225,773 total tokens** in the submission came from the separate live demo. [Submission demo and tests](../README.md#submission-demo-and-tests)

### Reproduce the generated-profile pair

Set up the [Python environment and pinned dependencies](../README.md#try-the-synthetic-review). Have a signed-in Codex CLI on `PATH` with access to `gpt-6.2-sol` and the options shown below. Run this from the repository root in PowerShell. It copies the invoice fixture into two fresh sibling temp directories outside the repo and copies the skill into the `with-skill` directory. Both sessions receive the exact prompt from `generated-prompt.txt`.

~~~powershell
@'
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import perf_counter

repo = Path.cwd()
root = Path(mkdtemp(prefix="segment-review-generated-"))
prompt = (repo / "benchmarks/generated-prompt.txt").read_text(encoding="utf-8")
env = {key: value for key, value in os.environ.items() if not key.upper().startswith("FLAGSMITH_")}
env.update(SEGMENT_REVIEW_PYTHON=sys.executable, PYTHONIOENCODING="utf-8")

print(f"Benchmark files: {root}", flush=True)
for arm in ("with-skill", "baseline"):
    trial = root / arm
    shutil.copytree(repo / "examples/invoice-review", trial / "examples/invoice-review")
    if arm == "with-skill":
        shutil.copytree(
            repo / "skills/segment-change-review",
            trial / ".agents/skills/segment-change-review",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    logs = root / "logs" / arm
    logs.mkdir(parents=True)
    event_path = logs / "events.jsonl"
    args = [
        "codex", "exec", "--model", "gpt-6.2-sol", "--ignore-user-config",
        "--ephemeral", "--skip-git-repo-check", "--approve-for-me",
        "-c", 'model_reasoning_effort="low"', "--json", "--cd", str(trial),
        "-o", str(logs / "last-message.txt"), "-",
    ]
    started = perf_counter()
    with event_path.open("w", encoding="utf-8") as out, (logs / "stderr.log").open("w", encoding="utf-8") as err:
        result = subprocess.run(args, cwd=repo, env=env, input=prompt, encoding="utf-8", stdout=out, stderr=err)
    seconds = round(perf_counter() - started, 1)
    if result.returncode:
        raise SystemExit(f"{arm} exited with code {result.returncode}. See {logs}.")
    events = [json.loads(line) for line in event_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    usage = [event["usage"] for event in events if event["type"] == "turn.completed"][-1]
    calls = sum(
        event["type"] == "item.completed" and event.get("item", {}).get("type") == "command_execution"
        for event in events
    )
    print(json.dumps({"arm": arm, "seconds": seconds, "shell_calls": calls, **usage}), flush=True)
'@ | & '.venv/Scripts/python.exe' -
~~~

For each arm, open `.segment-review/review.md` and `.segment-review/review.json` inside its trial directory. Check that eight profiles were evaluated, the shared rule returned `BLOCK`, and the report shows `bulk_export_ui` going from off to on in `lab-protected` for `plan=trial, region=CA`. The invoice-only alternative should return `PASS` with only the two intended staging changes. Check `logs/<arm>/events.jsonl` to confirm the skill arm called `.agents/skills/segment-change-review/scripts/review.py` and the baseline evaluated independently. Compare input totals only after both arms pass those checks. Timing and cache usage can vary between runs.

## Original-fixture benchmark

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

### Measured run for the original fixture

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
