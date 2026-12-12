---
applyTo: "**/tests/**,**/*.test.ts,**/*.test.tsx,**/*.spec.ts"
---

# Tests
- Always demonstrate a failing regression test before fixing a bug.
- Never use network services or the system clock in unit tests.
- Name cases by behaviour. Inject ports and create isolated SQLite files. Browser checks use the local API and disable tile requests.
