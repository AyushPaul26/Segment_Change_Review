# Trial Billing Portal

A one-page Flask app for the Segment Change Review demo. Choose a United States or Canada trial profile to see its live staging invoice preview and protected bulk export states. The app evaluates synthetic profiles against the local Flagsmith lab.

## Start the portal

Use the seeded lab at `http://127.0.0.1:38080`. The lab setup creates the environment keys and the two flags. [Start and seed the lab](../lab/README.md#start-and-seed)

From the repository root, set up Python 3.12, install the shared skill, and copy the four review inputs into the portal.

~~~powershell
python -m venv trial-billing-portal/.venv
& 'trial-billing-portal/.venv/Scripts/python.exe' -m pip install -r 'trial-billing-portal/requirements.txt'
python scripts/install_skill.py --project trial-billing-portal --agent antigravity
$fixture = 'trial-billing-portal/examples/invoice-review'
New-Item -ItemType Directory -Path $fixture -Force | Out-Null
foreach ($name in 'generated-intent.json','generated-capture.json','shared-rule.json','invoice-only-rule.json') {
    Copy-Item -LiteralPath (Join-Path 'examples/invoice-review' $name) -Destination $fixture
}
~~~

From `trial-billing-portal`, start the server and open `http://127.0.0.1:5001/`. The launcher loads the lab's SDK keys from the ignored bootstrap state into the app process.

~~~powershell
.\start.ps1
~~~

The seeded baseline displays **Off** for both flags and both trial profiles. **Unavailable** means the app could not evaluate the flag. The invoice and CSV are sample data.

## Open the same project in both agents

Open `trial-billing-portal` as the project folder in **Codex** and **Antigravity**. They both use `.agents/skills/segment-change-review/SKILL.md` inside that folder. In a fresh chat, invoke `$segment-change-review` in Codex or `/segment-change-review` in Antigravity. [Google Antigravity skill discovery](https://antigravity.google/docs/skills)

> Use Segment Change Review to review `examples/invoice-review/generated-intent.json` against `examples/invoice-review/generated-capture.json`. Run the installed reviewer with `.venv/Scripts/python.exe`. Generate profiles, check unintended changes, verify the invoice-only alternative, and save both reports under `.segment-review/codex-demo`.

In Antigravity, use `.segment-review/antigravity-demo` so it saves its own report. Expect seven generated profiles plus the one supplied profile, `BLOCK` on the shared rule for the Canadian trial, and `PASS` on the invoice-only alternative. Use the live review command for the separate Flagsmith CLI clip. [Recording script and live review command](../docs/cross-editor-demo-script.md)
