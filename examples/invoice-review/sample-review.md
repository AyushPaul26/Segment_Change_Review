# Segment Change Review

**Evidence** — Synthetic captured fixture

**Environments** — lab-staging, lab-protected

**Synthetic profiles** — trial-us, generated-001, generated-002, generated-003, generated-004, generated-005, generated-006, generated-007

**Freshness** — fixture

**Profile coverage** — 7 generated, 1 supplied across plan, region

**Capture fingerprint** — `4109d4fed08b189bfec79cb0aa7255ca1957dfcc66600d84361a2b2bb2ca0c9c`

## Shared rule — BLOCK

1 unexpected change(s) and 0 missing required change(s).

**Generated witness** — `plan=trial, region=CA`

**Direct overrides**

- lab-staging — invoice_preview
- lab-protected — bulk_export_ui

**Unexpected changes**

- lab-protected / bulk_export_ui / generated-003: OFF -> ON

**Observed changes**

- lab-staging / invoice_preview / generated-003: OFF -> ON
- lab-staging / invoice_preview / trial-us: OFF -> ON
- lab-protected / bulk_export_ui / generated-003: OFF -> ON

**Membership changes with an unchanged flag**

- lab-protected / bulk_export_ui / trial-us: OFF -> OFF. Profile joined the segment without taking its override.

## Narrower alternative — PASS

All required changes occurred within the allowed scope for the tested profiles.

**Direct overrides**

- lab-staging — invoice_preview
- lab-protected — none

**Observed changes**

- lab-staging / invoice_preview / generated-003: OFF -> ON
- lab-staging / invoice_preview / trial-us: OFF -> ON

The verdict covers these environments and synthetic profiles. [Regenerate the report and JSON evidence](../../README.md#try-the-synthetic-review).
