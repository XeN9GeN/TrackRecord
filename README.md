# TrackRecord — service books for track maintenance machines

An internal web service that keeps the full history of every railway track maintenance
(tamping/lining) machine our company equips and services: customer requests, calls, issues,
equipment installation and removal, software versions, ownership changes, acceptance
certificates, photos and videos.

Think of a car service book: open a machine's page and immediately see what equipment is
installed, who owns it now, which issues are still open and what happened before.

## Why

- Before a site visit or a call, engineers don't remember the machine's history and waste time reconstructing it.
- Complaints about "our system" are often caused by unresolved machine issues left over from installation.
- It is hard to recover what equipment is installed (serial numbers, production year, software version, who installed it and when).
- Machines change hands between customers and the history gets lost.

A complete history lets the team resolve more issues remotely, without an expensive trip to the machine.

## How it works

Every piece of information about a machine is a **log entry**: a record with structured fields
(kind, event date, who reported it, related equipment, issue status) and a free-text description
in Markdown, plus attachments. Entries of certain kinds (installation, removal, ownership change…)
update the machine's current state, so the machine page always shows the up-to-date
configuration and open issues, backed by the full history.

## Engineer workspace

After sign-in, `/overview/` shows fleet totals, machines needing attention, recent
entries, personal favorites and recently viewed machines. The machine directory stays
at `/`. Use **New entry** to choose a machine from any page.

- `/feed/` lists events by recording time, including write-offs without a machine.
  Filter by event date, kind or author. Search titles, machines, owners and serials.
- `/issues/` lists open issues oldest first. Filter by age or author and open the
  maintenance form with the issue already selected. Saving the work resolves it.

Directory, feed and issue searches require every term to match, possibly in different
fields. Substring matches always count. PostgreSQL `pg_trgm` also matches misspelled
words of five or more letters in names, regions and titles. Serial numbers are compared
as a whole for fuzzy matches when the query term has at least seven alphanumeric
characters including a letter. Numeric queries, factory numbers, tax IDs, phone numbers
and email addresses use substring matching only.

See [event order](docs/DOMAIN.md#event-order-and-integrity) for backdated entries
and [deployment](docs/DEPLOY.md#nightly-backups) for scheduled backups and restore drills.
Tests require the PostgreSQL 16 client utilities on PATH and a role with CREATEDB.

## Stack

| Layer | Choice |
|---|---|
| Application | Python 3.12, Django 5.2 LTS, one `core` app, server-rendered templates, vanilla JS (ADR-0001, ADR-0003) |
| Database | PostgreSQL 16 in development, tests and production; Russian full-text search, `pg_trgm` (ADR-0006) |
| Free text | Raw Markdown in the database, rendered with `markdown-it-py` and sanitised with `nh3` (ADR-0008) |
| Attachments | Outside the database: local volume in the MVP, S3-compatible storage later via `django-storages`; served by nginx after an auth check (ADR-0007) |
| History | The log itself (ADR-0002), text revisions of log entries (ADR-0010), `django-simple-history` for reference data |
| Auth | Local Django accounts with groups and `django-axes`; AD/LDAP or SSO later (ADR-0004) |
| UI language | English codebase, Russian UI via Django i18n (ADR-0005) |
| Runtime | gunicorn behind nginx, deployed with `docker compose` in the internal network |
| Tests | pytest, pytest-django |

A wiki engine is intentionally not part of the platform (ADR-0009); it may be added later as a
knowledge base linked from machine pages.

## Documentation

| Document | Contents |
|---|---|
| [docs/DOMAIN.md](docs/DOMAIN.md) | Domain model: glossary, entities, log entry kinds |
| [docs/ER_MODEL.md](docs/ER_MODEL.md) | ER model: tables, keys, constraints, indexes |
| [docs/ROADMAP.md](docs/ROADMAP.md) | MVP scope and what comes next |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Docker Compose deployment |
| [docs/adr/](docs/adr/) | Architecture decisions and their rationale |
| [AGENTS.md](AGENTS.md) | Setup, commands and coding rules for developers and AI agents |

## Status

Design is done, MVP development is in progress (see [ROADMAP](docs/ROADMAP.md)).
See [AGENTS.md](AGENTS.md) for local setup.
