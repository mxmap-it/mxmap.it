# Repository branding (#43)

- `github-social-preview.png` (1280x640): the GitHub social preview of `mxmap-it/mxmap.it`.
  Static and number-free on purpose, so it never goes stale. Rebuild with
  `uv run --with pillow python3 scripts/build_repo_preview.py`.
- GitHub has no API for this image: it is uploaded by the owner's session through the
  repository settings page (on the server: `/home/ubuntu/bin/gh-social-preview mxmap-it/mxmap.it assets/brand/github-social-preview.png`).
- Description, homepage and topics are set with `gh repo edit`.
- **If the definitive domain changes**, update the homepage, the description and this image.
