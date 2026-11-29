# Segment Change Review

A read-only Flagsmith Agent Skill that tells you which flags would change across environments if you edit one shared audience rule. It generates synthetic test profiles from declared trait values, runs from a coding agent or terminal, and produces a Markdown decision and JSON evidence.

## Evidence

A developer wants trial accounts to see invoice preview in staging. Staging's `invoice_preview` flag and the protected lab's `bulk_export_ui` flag share an early-access segment. A higher-priority rule keeps bulk export off for the supplied U.S. trial. The reviewer generates seven additional synthetic profiles from the declared traits and finds the Canadian trial that the spot-check missed.

| What we checked | What the review found |
| --- | --- |
| Shared rule, U.S. trial only | Bulk export would stay off. `PASS` for one profile. |
| Shared rule, all eight synthetic profiles | Bulk export would turn on in the protected lab for the generated Canadian trial. `BLOCK` |
| Invoice-only alternative, same eight profiles | U.S. and Canadian trials would get invoice preview in staging, and protected bulk export would stay off for both. `PASS` |

The report records the exact profile, flag, and before-and-after values. The demo app evaluates both flags against the disposable lab. [Sample review report](examples/invoice-review/sample-review.md) · [Trial Billing Portal](trial-billing-portal/README.md)

## Try the synthetic review

Use Python 3.12. The fixture uses the official Flagsmith SDK and works offline after dependencies are installed.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe skills/segment-change-review/scripts/review.py --intent examples/invoice-review/generated-intent.json --capture examples/invoice-review/generated-capture.json --output-dir .segment-review/generated-fixture
~~~

On macOS or Linux, use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`. Open `.segment-review/generated-fixture/review.md` for the decision and `review.json` for the evidence. Exit code **1** is the expected outcome for this fixture's blocked shared rule.

~~~text
Profile coverage: 7 generated, 1 supplied across plan, region
Shared rule: BLOCK
  Witness: lab-protected / bulk_export_ui / generated-003: OFF -> ON
  Generated profile: plan=trial, region=CA
Narrower alternative: PASS
~~~

The [example intent](examples/invoice-review/generated-intent.json) declares four plan states and two regions. It requires the staging invoice change for every tested `plan=trial` profile. The JSON evidence saves the witness profile so it can be added as a regression case in a later review.

## Submission demo and tests

[Submission demo (2:56)](https://www.youtube.com/watch?v=ONXm52YAIis) · [Jump to the live Codex run (2:18)](https://www.youtube.com/watch?v=ONXm52YAIis&t=138s)

At **2:18** in the **2:56 submission demo**, one Codex prompt runs the installed skill with `--live` against the disposable Flagsmith lab. The skill reads current settings through the official Flagsmith CLI, shows `BLOCK` and `PASS`, and saves the report opened on screen. Antigravity reproduces the verdicts in the same billing project using the same skill and the offline fixture.

[Full walkthrough (7:26)](https://www.youtube.com/watch?v=YtlNzkeTy3A)

The **live Codex demo** used **225,773 total tokens**, with 224,832 input tokens (including 203,648 cached input tokens) and 941 output tokens.

**37 tests passed** with the pinned Flagsmith CLI v2.0.0 contract test enabled. The contract test checks that the reviewer reads through the CLI using GET requests. [Run the tests](#verify-and-reproduce)

## Offline Codex benchmarks

| Paired offline run | Baseline input tokens | Skill input tokens | Fewer input tokens |
| --- | ---: | ---: | ---: |
| Generated-profile fixture | 210,245 | 156,131 | **25.7%** |
| Older run with the original fixture | 208,193 | 142,900 | 31% |

Each row is one pair of Codex sessions using the same prompt, model, and synthetic fixture within that pair. Input counts include cached tokens. Both sessions in the generated-profile benchmark reached the correct verdicts. The skill run took **38.6 seconds**, and the baseline took **79.9 seconds**. [Generated-profile prompt, reproduction steps, and results](benchmarks/README.md#generated-profile-benchmark) · [Older benchmark](benchmarks/README.md#measured-run-for-the-original-fixture)

## Use the skill in your coding agent

Segment Change Review is an [Agent Skill](https://agentskills.io/specification). Codex, Antigravity, Claude Code, OpenCode, Cursor, and GitHub Copilot in VS Code can load the same skill and run its Python reviewer.

From this repository, run these commands with Python 3.12. Use `--project .` to install in this repository and try the included fixture.

~~~sh
python scripts/install_skill.py --project "path/to/your/project"
python -m pip install -r skills/segment-change-review/requirements.txt
~~~

The installer copies the skill to the project directories below. To write just one directory, add `--agent claude-code` or another name from the table. An existing skill folder containing `SKILL.md` is preserved.

| Coding agent | `--agent` | Project directory | Invoke in chat |
| --- | --- | --- | --- |
| Codex | `codex` | `.agents/skills/` | `$segment-change-review` |
| Antigravity | `antigravity` | `.agents/skills/` | `/segment-change-review` |
| Claude Code | `claude-code` | `.claude/skills/` | `/segment-change-review` |
| OpenCode | `opencode` | `.agents/skills/` | `@segment-change-review` |
| Cursor | `cursor` | `.agents/skills/` | `/segment-change-review` |
| GitHub Copilot in VS Code | `copilot` | `.github/skills/` | `/segment-change-review` |

[Antigravity skills](https://antigravity.google/docs/skills) · [Claude Code skills](https://code.claude.com/docs/en/skills#choose-where-skills-load) · [OpenCode skill discovery](https://opencode.ai/docs/skills/#discovery) · [Cursor skill directories](https://cursor.com/docs/skills#skill-directories) · [VS Code skill locations](https://code.visualstudio.com/docs/agent-customization/agent-skills#skill-locations)

Open the target project in a fresh agent session. Give the agent access to the Python environment where you installed the requirements. If it uses a different Python by default, set `SEGMENT_REVIEW_PYTHON` to the full path of the interpreter in the agent's environment.

For a quick check in this repository, ask the agent to use Segment Change Review on `examples/invoice-review/generated-intent.json` and `examples/invoice-review/generated-capture.json`. Expect `BLOCK` for the shared edit, `PASS` for the alternative, and links to the saved reports. The [intent reference](skills/segment-change-review/references/inputs.md) explains how to describe your own changes.

You can also run the reviewer directly from any editor's terminal using the [fixture command above](#try-the-synthetic-review) or the live review command below.

## Review a live project

Install the official **Flagsmith CLI v2.0.0**. Use an operator-approved intent with the exact API origin, project, expected environments and segment IDs in place of the fixture IDs. Configure an appropriately scoped management credential outside the intent. For a self-hosted origin follow the CLI's host-specific credential naming. Supply synthetic profiles, declared synthetic `trait_domains`, or both.

~~~powershell
.\.venv\Scripts\python.exe skills/segment-change-review/scripts/review.py --intent path/to/approved-intent.json --live --output-dir .segment-review/live
~~~

Use `--flagsmith <path-to-flagsmith.exe>` if the pinned binary is not on PATH. The reviewer checks active consumers against environment documents and re-reads the source to detect drift. Generation checks the relevant segment rules and returns **INCONCLUSIVE** for unsupported targeting, missing trait domains or more than 64 cases. A pass covers the declared environments and tested Boolean flag outcomes. [CLI setup](https://docs.flagsmith.com/integrating-with-flagsmith/CLI)

## Verify and reproduce

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:SEGMENT_REVIEW_TEST_CLI = (Get-Command flagsmith).Source
.\.venv\Scripts\python.exe -m pytest tests/test_cli_contract.py -q
~~~

The optional contract test runs the official CLI against a temporary loopback API and checks that collection uses GET requests. The [disposable lab guide](lab/README.md) covers checking live Flagsmith evaluations in the demo. The [Codex comparison](benchmarks/README.md) describes the paired synthetic runs using the same prompt and fixture.

## How Flagsmith is used

The CLI reads the existing project, segment rules and flags attached to those segments in each environment. It exports the actual environment documents. The Python SDK replays identical synthetic profiles before and after the proposed rule, preserving the original IDs and flag precedence. The verdict compares the SDK's Boolean outputs with the intent. [Flagsmith CLI reference](https://flagsmith.github.io/flagsmith-cli/) · [Offline SDK](https://github.com/Flagsmith/flagsmith-python-client/blob/v6.7.0/flagsmith/offline_handlers.py)
