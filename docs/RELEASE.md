# Releasing alpi

This guide covers the Python package. For installation see
[INSTALL.md](INSTALL.md). The [desktop release](../desktop/RELEASING.md)
has its own workflow. The creator builds mobile with EAS.

## Prepare a release

1. From the repository root, run `python3 scripts/bump.py alpi`. A patch
   is the default. Pass `minor` or `major` as the last argument to advance
   that component. The script updates `pyproject.toml`, `alpi/__init__.py`
   and the project entry in `uv.lock` together.
2. Add `## vX.Y.Z — YYYY-MM-DD — short title` at the top of
   [CHANGELOG.md](../CHANGELOG.md), followed by up to three short bullets
   describing the effect on users or operators. Put breaking changes first.
   On a minor bump, move the previous minor unchanged to the top of
   [CHANGELOG-archive.md](../CHANGELOG-archive.md).
3. Run `python3 scripts/check_release.py` for a quick version check and
   `python3 scripts/validate.py` for the suites the change touches. Follow
   the [repository workflow](../AGENTS.md#workflow) for review and publication.
4. After the push, inspect `gh run list --commit <sha>` and the individual jobs.
   Check the published package and release assets separately from local tests.

## What runs on main

[The publish workflow](../.github/workflows/publish.yml) runs for changes to
`alpi/`, `tests/`, `pyproject.toml`, `uv.lock`, `CHANGELOG.md` or the workflow
itself. A successful workflow can mean that the version check skipped the release.

| Job | What it checks or publishes |
|---|---|
| `check-version` | Compares the project version to the latest `alpi-agent` version on PyPI. Equal versions skip the remaining jobs unless a manual run sets `force`. |
| `tests` | Runs `pytest -q`. Integration tests run locally and in the PR workflow. |
| `build` | Applies the [dependency audit](SECURITY.md#third-party-code), builds the source distribution and wheel with uv, then runs `twine check`. |
| `smoke` | Installs the wheel with `uv tool install` and checks the version and help on Python 3.11, 3.12 and 3.13 slim, Ubuntu 24.04 and Debian 12. |
| `publish-pypi` | Publishes via OIDC, creates the `vX.Y.Z` tag if missing and writes a GitHub release with the matching changelog excerpt and distributions. |

Docker and site publication have separate workflows. A successful package
publish does not establish that either has finished or that any installed
daemon has upgraded. Users can run `alpi update` or
`uv tool upgrade alpi-agent`.

## Recovery

- **Skipped version.** Compare the version reported by the gate with the
  intended release. An unchanged version normally needs no publication.
- **Failure before upload.** Check the first failed job. A manual run with
  `force=true` overrides only the version check.
- **Failure during or after upload.** Check which files and tags already
  exist before retrying. The PyPI upload precedes the GitHub release.
  Re-running the whole workflow does not replace existing PyPI files.
  Repair missing release metadata separately. Ship changed files under a
  new version.
- **OIDC rejected.** Check the Trusted Publisher for `alpi-agent` against
  the owner, repository and workflow filename in the publishing job.
- **Tag or release failed.** Check the job's `contents: write` permission
  and repository tag rules.

## Reviewing the LiteLLM pin

Compare the candidate with the surfaces used by `alpi/llm.py`, the provider
adapters and the model catalog. Observe the [cooldown](SECURITY.md#policy).
Check the real-model suite with the creator's test credentials and budget
before changing the supported range. Refresh the lock and validate the
package against the new range.
