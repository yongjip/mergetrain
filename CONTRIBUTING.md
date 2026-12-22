# Contributing to mergetrain

Thanks for your interest. mergetrain is a local-first merge-and-push queue for
coding-agent worktrees; see [README.md](./README.md) and [docs/](./docs/) for how
it works.

## Development setup

```sh
python -m pip install -e ".[dev]"
```

Python 3.10–3.15 are supported. PyYAML is the one required runtime dependency;
configuration must continue to use `safe_load`, preserve existing
`.mergetrain.yaml` files, and fail closed during typed policy validation.

## Before you open a PR

Run the same gates CI runs:

```sh
ruff check .          # lint + import order
mypy                  # type-check src/mergetrain
python -m pytest      # tests
```

- **Tests** live in `tests/`; cover any behaviour change. Real-git and
  concurrency tests are welcome — see `tests/test_git_runner.py` and
  `tests/test_store.py` for the patterns.
- **Installed wheel:** CI builds the wheel, installs it into a clean virtualenv,
  and runs `mergetrain demo --brief`, a self-checking walkthrough against real
  git repositories. Reproduce it with
  the commands in [docs/release.md](./docs/release.md#what-ci-verifies).
- **The machine contract** — every `--json` payload's shape, the `error.code`
  values, and `contract_version` — is guarded by
  `tests/test_contract_fingerprints.py`. If you change a JSON envelope, update its
  fingerprint, and bump `contract_version` when the *shape* changes.
- **English only** for everything that lands in the repo or tracker: issues, PRs,
  commit messages, comments, and docs.

## Changelog

Every user-facing change needs a [`CHANGELOG.md`](./CHANGELOG.md) entry under
`## Unreleased` at the top. Do not bump the version in the same change; the
release-preparation change bumps it once for everything pending (see
[docs/release.md](./docs/release.md#when-to-cut-a-release)).
`scripts/check_release.py` (run in CI) enforces that the current version has a
matching dated changelog heading.

## Commits & PRs

Keep each PR focused on one logical change, with a clear conventional commit
message. CI must be green before merge: `ruff` + `mypy` + `pytest` across the
[four routine combinations](docs/release.md#what-ci-verifies), package metadata, and a clean-wheel installation smoke test.
