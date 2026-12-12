---
name: triage-issue
description: Assess whether an issue is ready for Copilot
---

# Assess whether an issue is ready for Copilot

1. Extract the user outcome, observable acceptance criteria, area and likely files. For bugs require steps, expected result and actual result.
2. Estimate S for a focused change, M for several related edits, L for security design or broad work. Split L into independently testable issues.
3. Propose type, area and grade labels. Add copilot-ready only for S or M with complete criteria and no personal data, secrets or production access. Otherwise propose needs-human and ask specific questions. Return the decision and evidence without assigning.
