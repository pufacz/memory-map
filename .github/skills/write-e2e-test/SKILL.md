---
name: write-e2e-test
description: Translate acceptance criteria into a Playwright journey
---

# Translate acceptance criteria into a Playwright journey

1. Map each observable criterion to an assertion. Reuse web/playwright.config.ts and the isolated server pair.
2. Write a test in web/tests using roles and labels. Keep tiles offline, use generated photos and check persistence after reload.
3. Run make e2e. Report covered criteria and any gaps. Use event-based assertions without sleeps.
