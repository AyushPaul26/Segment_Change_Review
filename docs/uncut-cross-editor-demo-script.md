# Segment Change Review full walkthrough

The recording follows one continuous run in the Trial Billing Portal project. Keep the cursor visible and leave the actual navigation, command execution, and response times in the take. Add the female narration after the recording so each explanation matches what the viewer sees.

## Set up before recording

Start the disposable Flagsmith lab and the Trial Billing Portal. Open the portal in its own browser window. Open the same `trial-billing-portal` folder in Antigravity IDE. Use dedicated PowerShell windows for the actual Codex and Antigravity CLI sessions. Prepare fresh report directories and a copy of the synthetic fixtures. Keep credentials and unrelated windows outside the recording.

## On-screen actions and narration

| Chapter | What to show and do on screen | Narration |
| --- | --- | --- |
| The release request | Open the live Trial Billing Portal with the U.S. trial selected. Point to staging invoice preview and protected bulk export. Click Canada and let both flag states load. | “We’re working on a billing portal. Our release request is simple. Let trial accounts preview invoices in staging, our test environment. This portal asks Flagsmith what each account can see. Right now, invoice preview and bulk export are both off.” |
| Why a shared rule matters | Show the actual app code where it asks the Flagsmith SDK for flags using plan and region. Show that the two cards read different flags. | “Flagsmith uses audience rules, called segments, to decide who gets a feature. We could add trials to the shared early-access rule. But that same rule is connected to bulk export in a protected environment. Before we edit it, we need to check everything else it could change.” |
| Install the shared skill | Run the real installer and show the installed `.agents/skills/segment-change-review/SKILL.md` path in the billing project. | “That’s the job of Segment Change Review. It lives inside the project, so we can use the same skill from either coding agent. We give it a proposed change, the intended result, and synthetic test data.” |
| The U.S. spot-check | Run the supplied U.S.-only control on a copy of the fixture. Hold on the single-profile pass and the line showing bulk export stayed off. | “A quick check with one U.S. trial appears to pass. A higher-priority rule keeps bulk export off for this account. That result tells us about this one account.” |
| Review in Codex | Show the actual Codex command and the full prompt. Leave the agent’s tool calls and report output on screen as they arrive. Show seven generated profiles plus the supplied one, `BLOCK`, the Canadian witness, and `PASS`. | “I ask Codex to review the shared edit and check the invoice-only alternative. The skill generates seven more test accounts from the declared plan and region values. A Canadian trial would get bulk export in the protected lab. Codex’s review blocks that edit and saves the exact case.” |
| Switch to Antigravity | Bring Antigravity IDE forward. Show the same project name, portal source, intent, and installed skill. Open the dedicated terminal from the same project. Ask Antigravity to read the intent and explain the allowed flag change. Run the bundled reviewer in PowerShell, then ask Antigravity to read the freshly written reports and confirm both verdicts. | “Here’s the same billing project in Antigravity. We’ll use the same skill and captured configuration. Antigravity reads the proposed scope. PowerShell runs the local reviewer, and Antigravity checks what it saved.” |
| Read the fix | Open the fresh Antigravity Markdown report in the IDE. Scroll from the Canadian witness to the invoice-only `PASS`. Point to both staging invoice changes and the protected scope. | “Both agents found the same Canadian case. The invoice-only proposal enables invoice preview in staging for both trial regions. Protected bulk export stays off for the profiles we checked. The report records who was checked, what changed, and why a reviewer can take the narrower proposal forward.” |
| Verify against Flagsmith | Run the real pinned Flagsmith CLI and the reviewer in live mode against the local lab. Show the segment, consumer flag, and environment document read commands. Hold on the live verdicts and the read-back result. | “We can also review current settings. The official Flagsmith command-line tool reads the segments, the flags that use them, and the environment settings. The Python SDK evaluates the proposed changes locally. It gets the same two verdicts and confirms the source settings stayed the same.” |
| Show what happens with missing evidence | Run the generated-profile fixture copy with the region domain removed. Show `INCONCLUSIVE` for the shared rule. If the tests run in this take, show the actual test summary. | “When we withhold the region values, the skill cannot establish coverage for the shared rule. That review becomes inconclusive. This gives the release engineer a clear reason to pause and supply the missing input.” |
| Results and release decision | Show the recorded run’s token count, the verified report locations, and the actual test count if available. Finish with the invoice-only result or the live portal baseline. | “I’d take the invoice-only rule forward with this report. It gives a teammate the exact Canadian case to replay, and we completed the review before changing any flag settings.” |

## Prompts to show on screen

In Codex, show the request to run the installed reviewer.

> Use the installed Segment Change Review skill to review the proposal to enable invoice preview for trials in staging. Read the generated intent and the captured Flagsmith settings in `examples/invoice-review`. Run the installed reviewer, generate the test profiles, identify unintended flag changes, and verify the invoice-only alternative. Save the Markdown and JSON reports in the named output folder and show both verdicts and the exact case.

In Antigravity, show both read-only requests.

> Read the installed Segment Change Review skill and the generated intent. Explain the two proposals and the flag and environment an intended change can affect.

> Read the fresh Markdown and JSON reports from the PowerShell run. State both verdicts, the exact generated profile and protected flag behind the unexpected change, and both intended staging invoice changes.

Use separate output folders for both reviews. Label the live lab run, which reads Flagsmith directly. Save the exact model usage and results before writing the timed narration.
