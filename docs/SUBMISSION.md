# Submitting Radar Lab to the Dify Marketplace

**Do not run these steps until the founder approves submission.** Steps 1 and 3 are public actions.

## 0. Versioning

- Semantic versions. `manifest.yaml` has `version` and `meta.version` (keep them equal); `pyproject.toml` has the same number.
- A new Radar tool or a changed input means a minor bump (0.2.0). A fix means a patch bump (0.1.1).
- The plugin name `radar_lab` and author `radar-lab` must never change: renaming makes every customer sign in again.
- Each version is a new pull request with a new `.difypkg`.

## 1. Make the source readable to reviewers (needs approval)

The Marketplace pull request must name the source repository, and reviewers need to read it. The repo `tejas3732/radar-lab-dify-plugin` is private today. Choose one:
- Make it public (recommended: it holds no secrets, and the history was scanned), or
- Ask Dify whether a private repo with reviewer access is acceptable.

## 2. Build and check the package (local, nothing public)

```bash
cd ~/Downloads/Projects/radar-lab-dify-plugin-poc
.venv/bin/python scripts/gen_tools.py
.venv/bin/python -m pytest -q tests
dify plugin package . -o dist/radar_lab-0.1.0.difypkg
unzip -l dist/radar_lab-0.1.0.difypkg
python3 dify-marketplace-toolkit/validator/validate-difypkg.py dist/radar_lab-0.1.0.difypkg --output-dir dist/report --pr-body-file docs/PR_BODY.md
```

`unzip -l` must list no `.env`, `.connection-key`, `tests/`, `.venv/` or `.git/`.

## 3. Open the pull request (public, needs approval)

1. Fork `langgenius/dify-plugins`.
2. Create branch `add-radar_lab-0.1.0`.
3. Add the package at `radar-lab/radar_lab/radar_lab-0.1.0.difypkg`.
4. Commit with the message `add radar_lab 0.1.0`.
5. Open the pull request to `langgenius/dify-plugins` with the body in `docs/PR_BODY.md`.
6. Watch the CI checks: validation, secrets, OSV, disclosure, version, icon, install test. Answer reviewer questions.

No review time is published.

## 4. After it is listed

- Add the Marketplace link to getradarlab.com/mcp (Dify card) and to the README.
- Build 2 or 3 public workflow templates on the listed plugin (Template Marketplace rules require Marketplace plugins).
