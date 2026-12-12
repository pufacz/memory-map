---
applyTo: "**"
---

# Security and privacy
- Never read secrets, key material or local-photos.
- Never commit personal data or client material.
- Always validate actual image format, decoded dimensions and upload bytes before storage.
- Never join a user-controlled filename to a filesystem path.
- Always explain dependency additions in the PR.
- Report missing authorisation checks, leaked metadata and raw exception details. F03 tracks removal of source EXIF. Keep originals synthetic in the baseline.
