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

Docstrings follow the [Google style](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings),
enforced by ruff (`D` rules). Every public module, class, function and method needs one.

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

Releases are automatic. On every push to `main` that passes CI, the `bump` job in
`.github/workflows/ci.yml` checks the commits since the last tag. If any of them is a `fix`, `feat`
or breaking change, it bumps the version, updates `CHANGELOG.md`, pushes a
`bump: version X → Y` commit and a `vX.Y.Z` tag, and publishes a GitHub Release with that
version's changelog section and the built package. Run `git pull` afterwards to get the bump commit.

Preview what the next release will be with `uv run cz bump --dry-run`. Pushing a `v*` tag
manually also creates a release (`.github/workflows/release.yml`).
