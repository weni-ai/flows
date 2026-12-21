# Validate contacts_elastic locally

[Plan](plan.md) · [HTTP examples](contracts/README.md) · [Fixture model](data-model.md)

## Local preflight (2026-12-18)

Poetry's `.venv` is valid (macOS arm64, Python 3.11.16). `temba/settings.py` exists. Django loaded both URL variants and `TembaTestRunner.build_suite` found **21** current tests in `temba.api.v2.elasticsearch.tests`, also selected by CI's `temba.api`. The existing `APITest.test_contacts` and `ESIntegrationTest` labels resolved. The proposed `test_views.py` does not exist yet.

`docker ps` showed only unrelated PostgreSQL 17 containers on 55432 and 55498. Both IPv4 and IPv6 loopback refused connections on the configured PostgreSQL (5432), Redis (6379), Elasticsearch (9200) and Mailroom (8090) ports. Neither `./rp-indexer` nor `./mailroom` exists. The CLI help for Django tests and `code_check.py` loaded; **no tests or formatting gates ran**. These findings describe this checkout, not CI.

## Prepare a disposable harness

Run from the repository root. Use a dedicated environment with no real data or external service credentials. **`temba.settings_ci` sets `TEST.NAME` to the regular `temba` database**, which transaction tests flush. `-rebuild` replaces the `contacts` index; tests also clear Redis. Do not target a developer database, shared cluster or existing unrelated containers. Run serially, without `--parallel`.

Match `.github/workflows/ci.yml`: Python 3.11, Poetry, GDAL/PostGIS libraries, gettext and libmagic. Use the installed locked environment, or on a fresh checkout:

```sh
poetry env use 3.11
poetry install
test -e temba/settings.py || ln -s settings.py.dev temba/settings.py
```

Check any existing local settings first. The following examples assume CI's **disposable local defaults**. `docker/docker-compose.yml` has `database` and `redis` but no Elasticsearch; these standalone services pin CI versions instead. On Apple Silicon enable amd64 emulation for the containers and Rosetta for the Darwin binaries, or use a Linux amd64 harness.

```sh
docker ps --format '{{.Names}} {{.Image}} {{.Ports}}'
docker run --rm -d --name flows028-db --platform linux/amd64 -p 127.0.0.1:5432:5432 \
  -e POSTGRES_USER=temba -e POSTGRES_DB=temba -e POSTGRES_PASSWORD=temba postgis/postgis:15-3.5
docker run --rm -d --name flows028-redis -p 127.0.0.1:6379:6379 redis:7
docker run --rm -d --name flows028-es --platform linux/amd64 -p 127.0.0.1:9200:9200 \
  -e discovery.type=single-node -e xpack.security.enabled=false -e 'ES_JAVA_OPTS=-Xms512m -Xmx512m' \
  docker.elastic.co/elasticsearch/elasticsearch:7.10.1
docker exec flows028-db pg_isready -U temba -d temba
docker exec flows028-redis redis-cli ping
curl -fsS 'http://localhost:9200/_cluster/health?wait_for_status=yellow&timeout=30s'
```

Wait for `accepting connections`, `PONG` and ES yellow/green with `timed_out: false`. Stop if a port is already taken. Fetch the same release versions as CI in a clean checkout without existing binaries. Both releases publish Darwin and Linux **amd64**, not Darwin arm64. Use `platform=linux_amd64` on Linux. Verify the archives before extracting.

```sh
platform=darwin_amd64
assets=$(mktemp -d)
gh release download 1.0.1 -R weni-ai/rp-indexer -D "$assets" \
  -p "rp-indexer_1.0.1_${platform}.tar.gz" -p rp-indexer_1.0.1_checksums.txt
gh release download v7.1.22 -R rapidpro/mailroom -D "$assets" \
  -p "mailroom_7.1.22_${platform}.tar.gz" -p mailroom_7.1.22_checksums.txt
(cd "$assets" && rg --no-filename "_${platform}\.tar\.gz$" *_checksums.txt | shasum -a 256 -c -)
```

Require **both** files to report `OK`. Then:

```sh
tar -xzf "$assets/rp-indexer_1.0.1_${platform}.tar.gz" rp-indexer
tar -xzf "$assets/mailroom_7.1.22_${platform}.tar.gz" mailroom
test -x ./rp-indexer && test -x ./mailroom
export DJANGO_SETTINGS_MODULE=temba.settings_ci
export ELASTICSEARCH_URL=http://localhost:9200 MAILROOM_URL=http://localhost:8090
poetry run python manage.py migrate
./mailroom -db='postgres://temba:temba@localhost:5432/temba?sslmode=disable' \
  -redis=redis://localhost:6379/10 -log-level=info &
mailroom_pid=$!
```

Wait for Mailroom to listen on 8090. The existing `ESIntegrationTest` uses Mailroom for search and prints its local database URL; use only throwaway credentials and do not publish raw logs. The new endpoint tests should run `./rp-indexer -rebuild` from inside the test against `connection.settings_dict`, never against an independently supplied database.

## Run the checks

In the same shell, first check the existing use cases and the real indexer harness:

```sh
poetry run coverage run manage.py test --keepdb --noinput --verbosity=2 temba.api.v2.elasticsearch.tests.test_usecases
poetry run coverage run manage.py test --keepdb --noinput --verbosity=2 temba.contacts.tests.ESIntegrationTest.test_ES_contacts_index
```

After implementation, exercise the new client flows, then run all targeted tests together so the coverage report includes the use cases and existing `contacts.json` regression test:

```sh
poetry run coverage run manage.py test --keepdb --noinput --verbosity=2 temba.api.v2.elasticsearch.tests.test_views
poetry run coverage run manage.py test --keepdb --noinput --verbosity=2 \
  temba.api.v2.elasticsearch.tests temba.api.v2.tests.APITest.test_contacts
poetry run coverage report -m --include='temba/api/v2/elasticsearch/*.py'
```

The dev settings do not configure an OIDC backend. Tests must substitute only the provider backend factory as in [R6](research.md#r6-verify-the-actual-integration). Patching `authenticate` alone still fails in the authenticator constructor. No real user token is required.

Run the repository check in a clean implementation checkout. It runs `makemigrations`, Black, flake8 and isort, **can modify files**, and fails on an unstaged `git diff temba locale`, including unrelated changes. Review generated changes; do not suppress checks.

```sh
poetry run ./code_check.py --debug
git status --short
```

Expect all tests `OK`, no skips for the new flow, no migrations or formatting changes and exit zero. CI still requires `api`, `channels`, `core` and `others`.

## What the client tests must prove

1. Create two projects with separate membership and fields. Index real contacts with `false`, `False`, `FALSE`, ` false `, `true`, `no`, `0`, `n`, empty and absent values, plus a distractor field containing `false`. GET the [batch example](contracts/README.md#requests) using fixture UUIDs. Only the first four in-scope matches survive the intersection. Assert original casing, typed values, nulls, no inactive keys, unknown-key empty page and no cross-org data.
2. Compare `.json` and `.json/`, name and number search including WhatsApp variants, and initial `name=&page_size=100`: ten recent rows at most, no wrapper, null slots retained. Check search-only `next`, follow it with page size one, verify order, all repeated UUIDs and field filters, previous link, last-page null and gateway origin.
3. Exercise exact limits and one beyond each, malformed UUID/JSON and invalid value types; expect 400, no ES call. Absent/invalid bearer → 401, invalid scope/non-membership → 403. Verify no contact, field or index changes. Authorized unsupported verbs must not execute the GET.
4. Inject connection, timeout and transport failures at the ES client boundary. Require the exact 503 body, no partial results, one sanitized failure record and no sensitive data in captured telemetry.

Stop only the services created above when finished: `kill "$mailroom_pid"` and `docker stop flows028-es flows028-redis flows028-db`. In a separate staging check before flag expansion, verify gateway origin, request-line support for 500 UUIDs, p95 and peak traffic as described in the [plan](plan.md#compatibility-and-rollout).
