# Browser tests

Install the development dependencies and the Chromium build matching the pinned
Playwright version. On a Linux CI runner use `playwright install --with-deps chromium`.

```sh
.venv/bin/python -m playwright install chromium
.venv/bin/python manage.py compilemessages -l ru --ignore=.venv
.venv/bin/pytest -m browser
```

The default pytest run excludes browser scenarios. Use the same PostgreSQL 16
test setup as the server suite. Django creates a disposable test database and
serves source assets on a local port. Tests use synthetic data, browser storage
isolated per case and temporary attachment storage. Do not point the suite at
a production database. Set `CHROMIUM_EXECUTABLE` to an installed Chromium-based
browser for local troubleshooting.

On failure inspect `output/browser/<test>/failure.png` and open the trace
locally with `.venv/bin/python -m playwright show-trace <path-to-trace.zip>`.
Traces can contain test credentials, cookies and page content. Keep them private.

Use the existing model fixtures before requesting `page` (anonymous) or
`workspace` (authenticated). Complete synchronous ORM setup in those fixtures
before Playwright starts its event loop. Exercise the app through the browser
after that. Override `viewport` with a (width, height) pair to enable mobile
and touch emulation through 1024px.

## Visual checks

The reference images in `core/tests/browser/baselines/` show the login page
and an empty synthetic workspace at 390 and 1280 pixels. Use Linux with
DejaVu Sans installed. The comparison fixes the font, hides the caret and
disables animations. It fails if over 1% of viewport pixels differ by more
than 48 levels in any RGB channel. Smaller changes may pass. Inspect
`actual.png` and `diff.png` alongside the trace when the threshold is exceeded.

After an intentional change, inspect the new appearance, then run
`UPDATE_VISUALS=1 .venv/bin/pytest -m browser -k visual` locally. Review the
four PNGs before committing. CI never updates references. Keep diagnostics
under the ignored `output/` directory, separate from the test fixtures.

## Continuous integration

The application workflow runs the browser suite after the server and Node
tests on pushes and pull requests. CI installs Chromium headless shell and
DejaVu fonts. If the suite fails, only diagnostics from `output/browser/`
are uploaded as `browser-failures` for three days. No local reports are
included in the workflow.
