# Releasing besflash

Publishing to PyPI is automated and **token-free** via PyPI Trusted Publishing (OIDC).
The `publish` workflow (`.github/workflows/publish.yml`) builds and uploads the package
whenever a GitHub Release is published.

## One-time PyPI setup (you must do this once, in a browser)

Because the project doesn't exist on PyPI yet, register it as a *pending* trusted publisher:

1. Sign in at <https://pypi.org> (create an account if needed).
2. Go to <https://pypi.org/manage/account/publishing/>.
3. Under **Add a new pending publisher**, enter:
   - **PyPI Project Name:** `besflash`
   - **Owner:** `iwtga`
   - **Repository name:** `besflash`
   - **Workflow name:** `publish.yml`
   - **Environment name:** `pypi`
4. Save.

(Optional but recommended) In the GitHub repo: **Settings → Environments → New environment →**
`pypi`, and add yourself as a required reviewer so each publish needs a click to approve.

That's it — no secrets to paste, nothing to rotate.

## Cutting a release

1. Bump `version` in `pyproject.toml` and add a `CHANGELOG.md` entry.
2. Commit, tag, and push:
   ```bash
   git commit -am "chore: release vX.Y.Z"
   git tag -a vX.Y.Z -m "besflash vX.Y.Z"
   git push origin main --tags
   ```
3. Publish the GitHub Release for that tag (`gh release create vX.Y.Z --generate-notes`).
   Publishing the release triggers the `publish` workflow, which builds, runs
   `twine check`, and uploads to PyPI via OIDC.
4. Verify: `pipx install besflash` (or `pip install besflash`).

To re-run after the first release just publish the next tagged release — the trusted
publisher is already registered.
