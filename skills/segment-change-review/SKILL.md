---
name: segment-change-review
description: Use when reviewing a proposed Flagsmith audience or segment rule change that could affect multiple flags or environments, or when checking that an existing feature-specific segment keeps the change within the intended scope.
license: MIT
---

# Segment Change Review

Review changes to an existing Flagsmith segment against the intended flag, environment and synthetic profiles.

1. Use the provided intent and capture for a fixture review. For a live review, use a user-approved intent with the trusted API origin, expected environment IDs, segment IDs and exact allowed and required changes. Use declared synthetic `trait_domains` and trait selectors to generate profiles for an audience. Consult [the input contract](references/inputs.md) when creating or checking an intent.
2. Run the bundled reviewer once to produce both reports. Resolve `<skill>` to this folder. Use `SEGMENT_REVIEW_PYTHON` as the interpreter if it is set, or use Python with this skill's requirements installed. The `--capture` command runs offline with the supplied fixture.

   ~~~text
   python <skill>/scripts/review.py --intent <intent.json> --capture <capture.json> --output-dir .segment-review
   python <skill>/scripts/review.py --intent <intent.json> --live --output-dir .segment-review
   ~~~

3. Use the command's short output to report both verdicts, profile coverage when available, one concrete witness if present, and the saved report path. Exit codes 0, 1 and 2 represent pass, block and inconclusive for the original proposal.
4. If the reviewer returns `INCONCLUSIVE`, name the missing or inconsistent evidence from the summary. Describe a pass only for the checked environments and synthetic profiles.

The reviewer is the read-only Flagsmith entry point for this workflow. Keep credentials, identity traits and raw environment documents out of the conversation. Actual changes belong in the team's separately authorized change process.
