---
name: release-notes
description: Draft release notes from merged PRs between tags
---

# Draft release notes from merged PRs between tags

1. Identify the release tag and previous tag on its ancestry. Request the range and merged PR list from the maintainer if unavailable.
2. Match merged commits to PR numbers and linked issues. Group verified user changes under Features, Fixes and Migration notes. Flag uncertain links.
3. Include tests and privacy implications, omit secrets and private data, and return a Markdown draft for human approval.
