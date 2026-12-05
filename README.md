# ontoman

Utilities for managing, rendering and querying OWL ontologies, built on top of
[owlapy](https://github.com/dice-group/owlapy).

> **Status:** early development (`0.x`). The public API may change between minor versions.

## Installation

```bash
uv add ontoman            # core
uv add "ontoman[query]"   # + LLM/query tooling (dspy, pandas)
```

`ontoman.query` additionally requires `owlapy_bgp`, which is not published on PyPI and
must be installed separately.

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                           # create .venv and install deps + dev tools
uv run pre-commit install         # enable lint/format hooks on commit
uv run pytest                     # run tests
uv run ruff check .               # lint
uv run ruff format .              # format
```

## Versioning & releases

This project follows [Semantic Versioning](https://semver.org/), driven by
[Conventional Commits](https://www.conventionalcommits.org/) via
[commitizen](https://commitizen-tools.github.io/commitizen/). The version lives in
`pyproject.toml` and is exposed at runtime as `ontoman.__version__`.

Commit messages must follow `type(scope): description` (enforced by the `commit-msg` hook):

| Commit                              | Bump while `0.x` | Bump from `1.0` |
|-------------------------------------|------------------|-----------------|
| `fix: ...`, `perf: ...`             | patch            | patch           |
| `feat: ...`                         | minor            | minor           |
| `feat!: ...` / `BREAKING CHANGE:`   | minor            | major           |
| `docs:`, `test:`, `chore:`, `ci:`, `refactor:`, ... | none | none   |

Use `uv run cz commit` for an interactive prompt that writes the message for you.

To release:

```bash
uv run cz bump --dry-run          # preview the next version and changelog
uv run cz bump                    # bump version, update CHANGELOG.md, commit and tag vX.Y.Z
git push --follow-tags            # pushing the tag creates the GitHub Release
```

Pushing a `v*` tag runs `.github/workflows/release.yml`, which builds the package and
publishes a GitHub Release with that version's `CHANGELOG.md` section and the built files.
