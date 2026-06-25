# Contributing to Companion

Thanks for your interest in improving Companion! This is an early-stage
(`alpha`) project, so contributions of all sizes are welcome — bug reports,
docs fixes, new recognizers, or whole new tools for the toolbox.

## Ground rules

- **Privacy first.** Companion's entire reason for existing is that *no text
  ever leaves the machine*. Any change that introduces a network call on the
  sanitization path will be rejected. Model downloads happen only at setup time.
- Keep modules small and focused (see the existing `tools/pii/` layout).
- Prefer pure, testable functions; isolate AppKit/PyObjC glue in `app.py`.

## Development setup

```bash
git clone git@github.com:FrancoisChastel/Companion.git
cd Companion
./setup.sh        # creates .venv, installs deps, downloads spaCy models
./run.sh          # launches the menu-bar app
```

Requires macOS and Python 3.11+ (tested on 3.14).

## Running the tests

```bash
.venv/bin/python -m pytest -q
```

- **Unit tests** (`test_anonymize.py`, `test_recognizers.py`) are pure and run
  anywhere.
- **Integration tests** (`test_engine_integration.py`) need the spaCy model and
  auto-skip when it isn't installed.

New behavior should come with a test. We follow a TDD-friendly flow: write the
failing test first, then the implementation.

## Coding style

- PEP 8, type annotations on function signatures.
- Format with `black`, sort imports with `isort`, lint with `ruff` if available.
- No `print()` in app code — use the debug log helper in `app.py`.

## Submitting changes

1. Fork and branch from `main` (`git checkout -b feat/my-thing`).
2. Make focused commits using [Conventional Commits](https://www.conventionalcommits.org/)
   (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
3. Ensure `pytest` is green.
4. Open a pull request describing the change and how you tested it.

## Reporting bugs

Use the issue templates. For sanitization bugs, include a **minimal,
non-sensitive** sample of text that reproduces the problem and the detection
language you were using.
