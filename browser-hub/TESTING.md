# Browser Hub validation

The GitHub Actions workflow runs the security unit tests on pushes to the feature/browser-hub branch and on pull requests that change browser-hub files.

Local validation command:

```bash
cd browser-hub
pip install -r requirements-dev.txt
pytest -q
```

A green workflow run is required before this scaffold is considered test-validated. Browser Use remains intentionally disabled.
