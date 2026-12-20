# RCM analytics

A place to practice revenue cycle management (RCM) analytics: how healthcare providers get paid,
from booking a patient to collecting the last dollar. The data is provided and documented. The
models, analyses, dashboards and everything else are yours to build.

Read the [proposal](docs/proposal.md) for the purpose, the steps of the revenue cycle and what the
data covers. New to RCM? The [learning folder](learning/README.md) explains the business and data
problems and suggests what to build. It contains spoilers.

## All data is synthetic

Every patient, provider, address and identifier is invented, and meant to look it. Public programs
such as Medicare are named, but nothing here describes a real person. If something looks real,
please open an issue.

## Layout

| Folder | What is there |
|---|---|
| [`docs/`](docs/proposal.md) | What the project is for |
| [`learning/`](learning/README.md) | Business problems, data problems and ideas to build, for beginners |
| `data/` | The generated data, as CSV files and a DuckDB database |
| [`_data-generation/`](_data-generation/README.md) | What the data holds, and the code that makes it |
| [`domains/`](domains/registry.yml) | Which business domains exist, who owns them, how they work |
| [`tasks/`](tasks/registry.yml) | Which kinds of work exist and how each is organized |
| [`analytics-platform/`](analytics-platform/README.md) | Shared libraries, scripts, standards |

No tasks exist yet, and the only domain is the built-in `master`.

## Setup

You need [git](https://git-scm.com/) and [`uv`](https://docs.astral.sh/uv/), which installs the
right Python version itself.

```sh
git clone https://github.com/Max-Garza/rcm-analytics.git
cd rcm-analytics
uv sync
uv run pre-commit install
```

On Windows, if `uv` reports a hardlink error in a OneDrive folder, set the environment variable
`UV_LINK_MODE` to `copy`.

Check that everything works:

```sh
uv run python analytics-platform/scripts/check.py
```

The data is already there. To look at it:

```sh
uv run python -c "import duckdb; print(duckdb.connect('data/rcm.duckdb', read_only=True).sql('FROM raw.core__payer').df())"
```

To make it again, after changing the generator for example:

```sh
uv run python -m data_generation
```

## Start building

Work is organized by **task**, the kind of work, and then by **domain**, the part of the business.
Choose your own; the steps in the [proposal](docs/proposal.md#the-revenue-cycle) are one way to
think about domains. For example, on a [feature branch](#workflow):

```sh
uv run python analytics-platform/scripts/manage.py task onboard data-analysis \
  --description "One-off analyses." --domain-folders .
uv run python analytics-platform/scripts/manage.py domain onboard billing \
  --name "Billing" --description "Claims and payments." \
  --business-owner "Billing lead" "Sam Sample" sam.sample@example.com \
  --code-owner @your-github-handle
```

The [Claude skills](analytics-platform/README.md#claude-skills) can interview you and do the same.
See [commands](#commands) for the rest.

## Workflow

1. Create a feature branch: `git switch -c <name>`.
2. Make the change. Follow the
   [engineering standards](analytics-platform/docs/engineering-standards.md).
3. Run the check command. It changes no source files; `uv run ruff format .` and
   `uv run ruff check --fix .` fix much of what it reports for Python.
4. Commit and open a pull request. CI runs the same check command.

The local hooks refuse commits on `main` and run the checks, but they can be skipped. What
actually protects `main` is a GitHub ruleset, applied once by a repository administrator
with the [`gh`](https://cli.github.com/) CLI:

```sh
uv run python analytics-platform/scripts/protect_main.py
```

It requires one approving review. If you are the only maintainer, add `--approvals 0`.
GitHub does not offer rulesets for private repositories on every plan.

## Domains and ownership

A domain is a distinct part of the business. `master` always
exists, reserved for master data and shared concepts. [`domains/registry.yml`](domains/registry.yml)
names each domain's owners, and [`tasks/registry.yml`](tasks/registry.yml) says where in each
task folder the domain folders belong.

Work lives in `<task>/<domain>/<work>/` (some tasks add a sub-type above the domain), and that
domain is its primary owner. When another domain depends on it, add an `ownership.yml` to the
work folder:

```yaml
secondary_domains:
  - master
```

It applies to everything beneath that folder, unless a deeper `ownership.yml` replaces it.

### Folders organized by source

Some work is organized by source system instead of by domain, such as ingestion. The task
registry names those locations under `source_folders`. The path does not say who owns each
folder inside them, so its `ownership.yml` must:

```yaml
primary_domain: master
secondary_domains:  # optional
  - billing
```

Only a source folder may name a `primary_domain`. Folders beneath it inherit that primary and
may declare their own `secondary_domains`.

### Source documents

A domain or task can depend on documents, such as a procedure or an engineering standard. Its
registry entry lists them, each a file or a folder inside the repository:

```yaml
source_documents:
  - docs/proposal.md   # a file or a folder
```

`reviewed.yml`, beside the entry's documentation, records each document as someone last
reviewed it. A script compares the two, without AI. When something differs, look at the change,
update what it affects and record the review in the same pull request. The `domain-sync` and
`task-sync` [Claude skills](analytics-platform/README.md#claude-skills) guide you through that;
by hand:

```sh
uv run python analytics-platform/scripts/source_documents.py status
uv run python analytics-platform/scripts/source_documents.py diff domains/<slug>
uv run python analytics-platform/scripts/source_documents.py record domains/<slug>
```

`record` also takes paths, to record only some documents. A document awaiting review never
fails the check command.

Every Monday the [source documents workflow](.github/workflows/source-documents.yml) keeps one
GitHub issue, labeled `source-documents`, listing what awaits review and mentioning its code
owners. It closes the issue once nothing is left, needs no API key, and never records a review.
On a pull request that changes the workflow, the scripts, the registries or the documents, it
only shows what it would do, in the run's summary. To run it by hand:

```sh
gh workflow run source-documents.yml
```

GitHub pauses scheduled workflows in a public repository after 60 days without activity; turn
it back on from the Actions tab.

### Commands

[Claude skills](analytics-platform/README.md#claude-skills) can guide you through adding,
editing, deleting and syncing domains and tasks. To run the commands yourself, use
`uv run python analytics-platform/scripts/manage.py <command>`:

| Command | What it does |
|---|---|
| `validate` | Lists every inconsistency. The check command runs the same validation |
| `sync` | Creates missing domain folders and regenerates code owners |
| `codeowners` | Regenerates `.github/CODEOWNERS`; run it after changing an `ownership.yml` |
| `domain onboard <slug> --name <name> --description <text> --business-owner <role> <name> <email> --code-owner <@handle>` | Adds a domain and its folders |
| `domain delete <slug>` | Lists what would be removed; add `--yes` to remove it |
| `task onboard <slug> --description <text>` | Adds a task; see `--domain-folders` in its `--help` |
| `task delete <slug>` | Lists what would be removed; add `--yes` to remove it |

Deleting is refused while work elsewhere declares the domain as secondary, a source folder
declares it as primary, or a file elsewhere mentions one of its paths; the message names each
line to change first. Only full paths are
recognised, so a relative link such as `../<domain>/` is not caught. `master` cannot be deleted.

Deleting a task also removes it from the workspace in `pyproject.toml`, and is refused while
another project depends on its package. Run `uv lock` afterwards.

### Owners and protection

A copy gets the files but none of the GitHub settings, so `main` starts unprotected: apply the
ruleset as described under [Workflow](#workflow).

Replace the handles in `domains/registry.yml` with your own and run `codeowners`: GitHub
ignores owners who have no access to the repository.

Replace the business owners too; the one listed is made up. Whatever you put there is public in a
public repository and stays in its history, even after you change it.

Code owners are listed but their review is not required, because a single maintainer cannot
approve their own pull request. With more than one maintainer, set `require_code_owner_review`
to `True` in `analytics-platform/scripts/protect_main.py` and run that script again.

## License

[MIT](LICENSE)
