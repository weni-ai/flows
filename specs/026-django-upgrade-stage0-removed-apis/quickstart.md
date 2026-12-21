# Quickstart: validar a troca das APIs removidas e o filtro de avisos

**Feature**: `026-django-upgrade-stage0-removed-apis` | **Plan**: [plan.md](plan.md)

Guia de validação do PR. Não contém implementação. Desenho em [plan.md](plan.md); decisões e medições em [research.md](research.md).

Todo comando abaixo compara contra o merge-base, e não contra `main` local, que pode estar desatualizado:

```sh
git fetch origin main
BASE=$(git merge-base origin/main HEAD)
```

## Ambiente local

O CI (`.github/workflows/ci.yml`) roda com `DJANGO_SETTINGS_MODULE=temba.settings_ci` e `temba/settings.py` como link para `temba/settings.py.dev`. Ele sobe:

- PostgreSQL 15 com PostGIS 3.5 e Redis 7;
- Elasticsearch 7.10.1;
- rp-indexer 1.0.1;
- Mailroom 7.1.22, ligado ao banco `temba` e ao Redis db 10.

Os testes que importam fluxos para o banco dependem do Mailroom rodando em `localhost:8090`. Para reproduzir localmente:

```sh
ln -sf settings.py.dev temba/settings.py
export DJANGO_SETTINGS_MODULE=temba.settings_ci
./mailroom -db=postgres://temba:temba@localhost:5432/temba?sslmode=disable -redis=redis://localhost:6379/10 -log-level=info > mailroom.log &
```

Falhas do ambiente local, que já acontecem em `main` e não são desta spec:

- erros de GEOS em `temba.locations`;
- `temba.contacts.tests.ESIntegrationTest.test_ES_contacts_index`, que depende do Elasticsearch e do rp-indexer.

Antes de começar, rode a suíte uma vez em `origin/main` e guarde a lista de falhas. O PR não pode acrescentar nenhuma falha a essa lista. O resultado que vale é o dos quatro grupos do CI.

## Gates

```sh
poetry run coverage run manage.py test --keepdb --noinput
poetry run python manage.py makemigrations --check --dry-run
./code_check.py
```

Esperado:

- os quatro grupos do CI verdes (AC-4);
- `makemigrations --check` sem saída e `./code_check.py` com "Code looks good" (AC-5);
- nenhum `# pragma: no cover`, `skip`, `expectedFailure` ou `# noqa` novo em `temba/`:

```sh
git diff "$BASE" -- temba | rg '^\+.*(pragma: no cover|skip|expectedFailure|noqa)'
```

Esperado: vazio. O `rg` olha só `temba/`, porque os documentos da spec citam essas palavras.

## Inventário (AC-3, FR-001)

Os dois comandos da seção "Inventário" da [spec](spec.md):

```sh
rg -n -t py -e '\bugettext\w*' -e '\bungettext\w*' -e '\bforce_text\b' -e 'django\.conf\.urls import .*\burl\b' \
   -e '\burlquote' -e '\burlunquote\b' -e 'is_safe_url' -e '\.is_ajax\(' -e 'django\.utils\.timezone\.utc' temba
rg -n '(^|[^.\w])timezone\.utc\b' $(rg -l -t py '^from django\.utils import (.*\b)?timezone\b' temba)
```

```sh
poetry run python manage.py test temba.tests.tests_removed_in_django40 --keepdb
```

Esperado: o teste passa e os dois `rg` ficam vazios. Em `1e51a6cfa`, antes das trocas, os `rg` davam 211 arquivos e dez linhas ([research.md](research.md) R6).

## Guarda de diff (XVI)

A lista de arquivos permitidos é o inventário recalculado sobre o merge-base, mais os documentos e os arquivos que a spec cita. Ela junta o diff contra o merge-base com os arquivos untracked, porque `git diff` não lista arquivo novo:

```sh
expected() {
  git grep -l -P -e '\bugettext\w*' -e '\bungettext\w*' -e '\bforce_text\b' -e 'django\.conf\.urls import .*\burl\b' \
    -e '\burlquote' -e '\burlunquote\b' -e 'is_safe_url' -e '\.is_ajax\(' -e 'django\.utils\.timezone\.utc' "$BASE" -- 'temba/*.py'
  git grep -l -P '(^|[^.\w])timezone\.utc\b' "$BASE" -- \
    $(git grep -l -P '^from django\.utils import (.*\b)?timezone\b' "$BASE" -- 'temba/*.py' | sed "s/^$BASE://")
}
{
  git diff --name-only "$BASE"
  git ls-files --others --exclude-standard
} | sort -u \
  | comm -23 - <(expected | sed "s/^$BASE://" | sort -u) \
  | rg -v '^(specs/026-django-upgrade-stage0-removed-apis/|specs/024-django-5-2-upgrade/spec\.md|specs/025-django-upgrade-stage0/spec\.md|WENI-CHANGELOG\.md|temba/tests/tests_removed_in_django40\.py|\.specify/feature\.json$|\.cursor/rules/specify-rules\.mdc$)'
```

Esperado: vazio. Em `1e51a6cfa`, `expected` lista 214 arquivos. `temba/settings_common.py` já está nela, por causa do `ugettext_lazy`. Só os dois arquivos de ponteiro levam `$`. Se a FR-008 se aplicar (PR com 2.000 linhas ou mais), acrescente `\.specify/memory/constitution\.md$` ao padrão.

## Testes da 025 intactos (AC-2)

```sh
git diff "$BASE" -- temba/utils/tests.py
poetry run python manage.py test temba.utils.tests.TimezoneParityTest temba.utils.tests.HamlTemplatesCompileTest --keepdb
```

Esperado: o diff vazio e os dois testes passando. `temba/utils/tests.py` não usa nenhuma API da FR-001 e não está no inventário.

## Rotas e redirects (FR-005, IX)

```sh
git diff "$BASE" -U0 -- temba | rg '^\+.*<(int|uuid|slug|str|path):'
poetry run python manage.py test temba.api.v2.templates temba.contacts temba.msgs --keepdb
```

Esperado:

- o `rg` vazio;
- `temba/api/v2/urls.py` com `re_path(r"^templates/translations/(?P<template_id>\d+)$", ...)`;
- os testes de `templates_translation_by_id` e dos redirects com `url_has_allowed_host_and_scheme(..., allowed_hosts=...)` passando.

## `locale/` intacto (FR-003)

```sh
git diff "$BASE" --stat -- locale
```

Esperado: vazio.

## Filtro de avisos (FR-004)

O primeiro bloco `if TESTING:` tem o filtro:

```sh
awk '/^if TESTING:/ { inside = 1; next } inside && /^[^[:space:]]/ { exit } inside' temba/settings_common.py
```

Esperado:

- a saída tem `warnings.filterwarnings("error", category=RemovedInDjango40Warning, module=r"temba\.")`;
- o `next` impede que a linha inicial seja testada como fim do intervalo;
- o `exit` para na primeira linha sem indentação depois do bloco, e por isso os blocos `if TESTING:` das linhas 223 e 1223 não entram.

Verificação manual do cenário 2 da US1, sem commitar:

1. Acrescente `from django.utils.translation import ugettext_lazy` e `_PROBE = ugettext_lazy("x")` no fim de `temba/utils/text.py`.
2. Rode `poetry run python manage.py test temba.utils.tests.InitTest --keepdb`. Esperado: falha no `django.setup()` com `RemovedInDjango40Warning`.
3. Reverta e rode de novo. Esperado: passa, e `git status` volta ao que a guarda de diff permite.

## Changelog e fechamento da 025 (FR-006, FR-007)

```sh
git diff "$BASE" -U0 -- WENI-CHANGELOG.md
rg -n '^\| 0 — preparação no 3\.2 \| \[025' specs/024-django-5-2-upgrade/spec.md
rg -n '^\*\*Status\*\*' specs/025-django-upgrade-stage0/spec.md
```

Esperado:

- no changelog, `+3.115.6`, `+----------` e um `+* chore:` citando a preparação para o Django 4.2, acima do `3.115.5` (ou acima da versão que estiver no topo de `main` no merge);
- a linha da 025 terminando em `| em main desde 2026-12-03 |`;
- `**Status**: Implemented`.

## Tamanho do PR (Principle I, FR-008)

```sh
git diff --shortstat "$BASE" -- . ':(exclude)poetry.lock' ':(exclude)locale/*/LC_MESSAGES/*.mo'
```

Esperado: a soma de inserções e remoções abaixo de 2.000. A estimativa vigente de [research.md](research.md) R7 é 1.974. Com tudo commitado, nada fica de fora do diff. Antes disso, some as linhas dos arquivos untracked.

Se a soma der 2.000 ou mais, executar a T019: gravar no Principle I a exceção da D-3, com bump MINOR de 3.2.0 para 3.3.0 no Sync Impact Report.
