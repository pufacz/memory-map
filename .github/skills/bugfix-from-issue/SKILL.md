---
name: bugfix-from-issue
description: Fix a reproducible GitHub issue with a regression test
---

# Fix a reproducible GitHub issue with a regression test

1. Reproduce the reported steps against synthetic data. Record expected and actual results.
2. Write the smallest failing test. Record the failure and isolate its root cause before editing implementation.
3. Fix only that cause. Rerun the test and make check. Update docs as needed. Draft the PR with issue, AI use, root cause, failure before and result after.
