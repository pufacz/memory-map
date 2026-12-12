---
name: team-media-add-image-transform
description: Add an image transformation with Pillow
---

# Add an image transformation with Pillow

1. Specify expected dimensions, orientation and metadata contract in the linked issue.
2. Generate a small synthetic fixture and a rotated variant. Write assertions for both before implementing.
3. Implement a bounded transform behind the media interface. Test corrupt input and verify the source bytes are unchanged.
