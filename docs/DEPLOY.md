# Docker deployment

[`compose.yaml`](../compose.yaml) defines PostgreSQL 16, Django under Gunicorn and a local
HTTP edge on `127.0.0.1:8080`. It keeps PostgreSQL data, media and collected static files in
named volumes. For a network deployment, the default [`compose.override.yaml`](../compose.override.yaml)
uses the host nginx for TLS, binds Gunicorn to `127.0.0.1:8000` and shares `media/` and
`staticfiles/` with the host.

## First start

Install Docker Engine with the Compose plugin on the host, then prepare the environment:

```bash
cp .env.example .env
# Edit .env: set a new SECRET_KEY, DEBUG=False, a strong URL-safe POSTGRES_PASSWORD,
# ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS.
```

The `web` service overrides `DATABASE_URL` for the container network and connects to the `db`
service. The `DATABASE_URL` value in `.env` remains suitable for local development.

For local HTTP development, start the base stack and open `http://127.0.0.1:8080/`.

```bash
docker compose -f compose.yaml up -d --build
docker compose -f compose.yaml ps
```

For a network deployment, configure the [host reverse proxy](#host-reverse-proxy) and run
`docker compose up -d --build` with the default override. The web container runs migrations,
compiles the Russian catalog and collects static files before starting Gunicorn.

Create an administrator once:

```bash
docker compose exec web python manage.py createsuperuser
```

Assign Engineer or Administrator to users who need to read the application. Django's
staff flag also controls entry to the admin site.

To populate an empty demo database, enable `DEMO_MODE` for the one-off management command.
The imported authors are inactive and have unusable passwords. Create a separate account
for each operator who needs to sign in.

```bash
docker compose exec -e DEMO_MODE=True web python manage.py seed_demo
```

If an older demo install already has active seeded accounts, review those accounts and
disable unused accounts or rotate exposed credentials. Keep accounts referenced by log entries
to preserve authorship.

To add the extended dataset to a demo database, run the command with an existing account that
can add log entries. The extended dataset uses `DEMO-` factory and serial numbers and can be
loaded once per database. Repeating the command skips a batch that is already present.

```bash
docker compose exec web python manage.py seed_demo --append --author your_username
```

## HTTPS

Set the public hostname and HTTPS origin in `.env` for the host nginx deployment.

```dotenv
ALLOWED_HOSTS=example.internal
CSRF_TRUSTED_ORIGINS=https://example.internal
```

The host Compose override enables secure cookies and HTTPS redirects. Keep Gunicorn bound
to loopback or on a private network accessible only to the trusted proxy. nginx overwrites
`X-Forwarded-Proto` with the connection scheme and `X-TrackRecord-Client-IP` with the client
address. Axes uses the client address and submitted username together for login lockouts.
If another trusted load balancer sits in front of nginx, configure nginx's real IP handling
for that balancer's addresses before forwarding the address to Django.

## Updates and backups

After code or dependency changes:

```bash
docker compose build web
docker compose up -d
docker compose logs -f web
```

After changing Python dependencies or updating for an advisory, refresh the runtime lock
with `uv pip compile --upgrade --python .venv/bin/python --output-file requirements.lock requirements.txt`
and run the tests. Docker and the development requirements use this lock. GitHub Actions
audits the pinned runtime dependencies on pull requests, pushes to main and weekly.

### Nightly backups

The `backup` command exports a repeatable-read PostgreSQL snapshot to `database.dump`
and copies its referenced originals and previews to `media/`. Concurrent uploads after
the snapshot belong to the next backup. Unreferenced files are excluded. Originals
are checked against SHA-256. Immutable files from the last successful copy are hard
linked, so each timestamped directory can be restored independently. Keep the backup
tree private and immutable, including when restoring. Copy files out before editing.
A failed run exits nonzero and leaves earlier snapshots in place.

Use a separate, monitored filesystem with hard-link support. Provision a private
directory (mode 0700, owned by the web container UID, normally 1000) and set its
absolute path in `BACKUP_DIR` in `.env`. Keep it outside the checkout and all served
directories. Arrange off-host replication and retention according to site policy.
The command never prunes old copies. Monitor disk space and timer failures.

The supplied user timer runs at 02:00 host time and catches missed runs. It assumes
a checkout at `~/TrackRecord`, a running Compose database, a rebuilt web image and
a user with Docker access. Adjust the two paths in the service for other checkouts.
For the local HTTP stack set `COMPOSE_FILE=compose.yaml` in the service environment
so the job reads the named media volume. Enable lingering for unattended execution
if the user manager stops on logout.

```bash
mkdir -p ~/.config/systemd/user
cp deploy/trackrecord-backup.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user start trackrecord-backup.service
journalctl --user -u trackrecord-backup.service -n 20
systemctl --user enable --now trackrecord-backup.timer
systemctl --user list-timers trackrecord-backup.timer
```

Outside Compose, use PostgreSQL 16 client tools on PATH and run
`.venv/bin/python manage.py backup /absolute/private/directory` with the application's
database and storage settings.

### Restore drill

Use a separate Compose project with a clean checkout, empty database and empty media
volume, matching credentials and the same code revision. Keep web traffic disabled.
Set `COPY` to one completed snapshot directory. Set `TIME_ZONE` in the restore
environment to the value in `$COPY/timezone.txt` before checking last contact dates.
Changing zones can shift midnight timestamps into the previous day.
With the default host override, run:

```bash
docker compose up -d --wait db
docker compose exec -T db sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$COPY/database.dump"
docker compose run --rm --no-deps -T --entrypoint cp -v "$COPY/media:/restore:ro" web -R /restore/. /app/media/
docker compose run --rm --no-deps -T --entrypoint python web manage.py check_log_state
docker compose run --rm --no-deps -T --entrypoint python web manage.py check_attachments
```

Use the same Compose files throughout the drill. Verify a sample entry and download
before serving traffic. Repeat regularly and after changing backup tooling.

## Host reverse proxy

Use [the host nginx example](../deploy/nginx-https.conf.example) with
[`nginx-upload-limits.conf`](../deploy/nginx-upload-limits.conf) in nginx's `http` context.
Set the public hostname, TLS certificate paths and absolute paths to the repository's
`staticfiles/` and `media/` directories. The example redirects public HTTP to HTTPS and
forwards application requests to `127.0.0.1:8000`. Check the installed configuration
with `nginx -t` before reloading. If an old Gunicorn service occupies port 8000, stop it
before starting the Compose stack.

TCP 80 and 443 must be forwarded by the router to this host. Some routers reserve
those ports for their own web interface and refuse a UPnP mapping with
`ConflictInMappingEntry`; add the forwarding rule in the router interface or use
another external port.

For a non-standard public HTTPS port, set it in the redirect, TLS listener and
`CSRF_TRUSTED_ORIGINS`. The example forwards `$http_host` to preserve the incoming port.

## Attachments

Entries accept multiple files in a single submission, up to 24 MiB combined. nginx
limits the whole request to 25 MiB, including form data. The supplied nginx configurations
allow two concurrent attachment-capable write requests overall and one per client IP.
The application caps each account's total stored original attachments at
`ATTACHMENT_USER_QUOTA_MIB` (1024 MiB by default), including files uploaded before the cap was
introduced. Set a filesystem or volume budget for total media usage, including thumbnails.
For the host reverse proxy, declare `/protected-media/` as an `internal` location
with an `alias` pointing to the media directory and
`add_header X-Content-Type-Options nosniff always;`. Ensure nginx can read the files.

Django issues an internal redirect after authenticating the download. With Django's
development server, file streaming is enabled by default when `DEBUG=True`.
Compose always enables the nginx redirect.

After a restore, check that originals match their stored checksums and that the
media directory contains the expected files:

```bash
docker compose exec web python manage.py check_attachments
```

## Static asset releases

With `DEBUG=False`, the entrypoint runs `collectstatic` before Gunicorn starts.
Django uses `staticfiles.json` in `STATIC_ROOT` to resolve template paths to
content-hashed URLs. Keep this directory on the shared persistent volume.
User attachments use a separate storage backend and are never served here.

Apply the nested cache rule from the matching nginx example, check with
`nginx -t` and reload nginx. Only names with a 12-digit hexadecimal hash
get a one-year lifetime. Check a CSS URL from the login page for HTTP 200
and `Cache-Control: max-age=31536000`. Unversioned URLs should revalidate.

Do not clear the live directory during upgrades. Existing tabs and rollback
releases may still request older assets. For periodic cleanup, build the
current release in a fresh directory, retain the hashed files referenced by
manifests for the supported rollback window, and switch nginx and the
application together during maintenance. Retire the old volume only after
verifying the new release and expiring the rollback window.
