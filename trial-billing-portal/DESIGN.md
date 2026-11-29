---
version: alpha
name: Trial Billing Portal
description: Two live feature-access views for a synthetic trial account.
colors:
  canvas: "#eaf0f8"
  paper: "#ffffff"
  ink: "#172641"
  muted: "#465a75"
  outline: "#cdd8e7"
  accent: "#245495"
  accent-tint: "#e1ebfa"
  protected: "#202c45"
  protected-inset: "#2d3e5d"
  protected-muted: "#c6d4ec"
  success: "#15603d"
  success-tint: "#daefe3"
  attention: "#85451b"
  attention-tint: "#f6e7d4"
typography:
  display:
    fontFamily: "Cambria, Georgia, serif"
  body:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif"
  code:
    fontFamily: "'Cascadia Mono', Consolas, monospace"
rounded:
  panel: "14px"
  control: "8px"
spacing:
  page-width: "1120px"
  gap: "22px"
components:
  feature-panel:
    rounded: "{rounded.panel}"
  region-picker:
    rounded: "{rounded.control}"
---

# Trial Billing Portal design

The staging panel borrows the typography and top rule of a printed invoice. The darker protected panel makes the second environment easy to spot in recorded footage. Keep the region picker above both panels so one selection applies to both evaluations.

Display flag states in words. **On** exposes the sample feature, **Off** reflects the lab evaluation, and **Unavailable** explains how to recover from a connection or configuration failure. Use native links for the region picker and the sample CSV. The interface uses English and synthetic USD billing data.

[portal.css](static/portal.css) owns the runtime tokens and mirrors their names here. The two panels stack below 720px. Keep visible keyboard focus and preserve the selected region in the URL.
