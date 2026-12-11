---

description: "Task list for 026-django-upgrade-stage0-removed-apis"
---

# Tasks: etapa 0 do upgrade do Django, parte 2 — APIs removidas no Django 4.0 e filtro de avisos

**Input**: `specs/026-django-upgrade-stage0-removed-apis/` ([spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md))

**Tests**: `RemovedDjango40ApiInventoryTest` (AC-3). O filtro da FR-004 e a suíte existente cobrem o comportamento.

**Organization**: uma user story (US1), um PR, oito commits ([plan.md](plan.md), "Commits"). Um nono commit só existe se T019 rodar. Não há fase Foundational.

**Regras de todas as tarefas**:

- `temba/utils/tests.py` (`TimezoneParityTest` e `HamlTemplatesCompileTest`, da 025) não muda.
- Nenhuma asserção existente muda (FR-002).
- Nenhum `msgid` de `locale/` muda (FR-003).
- Nenhum conversor de rota (FR-005).
- Nenhum `# pragma: no cover`, `skip` ou `# noqa` novo.
- `pyproject.toml` e `poetry.lock` não mudam.

**Variáveis**: `BASE=$(git merge-base origin/main HEAD)` e `DU="uvx --python 3.11 django-upgrade==1.33.0 --target-version 3.2"`. Rode em `bash`, porque no zsh `$DU` sem aspas não é dividido em palavras. `FILES=$(cat /tmp/026-files.txt)` é a lista gravada em T002 e não é recalculada entre os fixers.

**Checkpoint de cada commit**: `./code_check.py` limpo e os testes indicados verdes, sem falha nova em relação à linha de base de T001.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: pode rodar em paralelo (arquivo diferente, sem dependência pendente)
- **[Story]**: US1, conforme [spec.md](spec.md)

---

## Phase 1: Setup

**Purpose**: linha de base antes de qualquer troca.

- [X] T001 Linha de base em `origin/main`:
  - `git fetch origin main` e `git diff --stat "$BASE" -- temba` vazio, para confirmar que o código da branch é o de `origin/main`;
  - ambiente local do [quickstart.md](quickstart.md): Mailroom 7.1.22, rp-indexer, Elasticsearch e `DJANGO_SETTINGS_MODULE=temba.settings_ci`;
  - rodar `poetry run coverage run manage.py test --keepdb --noinput`, `./code_check.py` e `poetry run python manage.py makemigrations --check --dry-run`;
  - registrar as falhas em `/tmp/026-baseline.txt`, fora do repositório. São do ambiente e não são corrigidas aqui: os erros de GEOS em `temba.locations`, `temba.contacts.tests.ESIntegrationTest.test_ES_contacts_index` e o que depender de serviço local.
- [X] T002 [P] Registrar para a descrição do PR o hash de `$BASE`, `django.get_version()` (esperado `3.2.25`) e `$DU --version` (esperado `1.33.0`). Refazer os dois comandos de inventário da spec. Gravar a saída de `rg -l` do primeiro, ordenada, em `/tmp/026-files.txt`. Se as contagens diferirem de R6 (211 arquivos e dez linhas), usar as novas e anotá-las.

**Checkpoint**: linha de base registrada; a árvore de código é a de `origin/main`.

---

## Phase 2: User Story 1 — código sem APIs removidas no Django 4.0 (Priority: P1) 🎯 MVP

**Goal**: `temba/` deixa de usar as APIs da FR-001, e o filtro da FR-004 quebra a suíte se alguma voltar.

**Independent Test**: os quatro grupos do CI verdes com o filtro ativo, e os dois comandos de inventário vazios. O cenário 2 da US1 quebra o `django.setup()` dos testes.

### Fixers do `django-upgrade` (D-1, R2)

- [X] T003 [US1] `$DU --only utils_translation $FILES`. Esperado: 189 arquivos e 197 linhas trocadas (R7). Depois:
  - `./code_check.py`, que junta imports pelo isort;
  - suíte completa, porque os 189 arquivos cobrem quase todos os apps;
  - commit `refactor: replace ugettext with gettext`.
- [X] T004 [US1] `$DU --only django_urls $FILES`. Esperado: 28 arquivos, com o `include` movido para `django.urls`; só `django.conf.urls.static` sobra em `temba/urls.py` (R2). Ainda sem commit.
- [X] T005 [US1] R3.1, no mesmo commit de T004: em `temba/api/v2/urls.py`, a rota `templates/translations/<int:template_id>` volta a `re_path(r"^templates/translations/(?P<template_id>\d+)$", ...)`. Conferir que `git diff "$BASE" -U0 -- temba | rg '^\+.*<(int|uuid|slug|str|path):'` volta vazio (FR-005). Depois:
  - `./code_check.py`;
  - suíte completa, porque `temba/urls.py` é a raiz de rotas de todos os testes de view;
  - commit `refactor: replace url with path and re_path`.
- [X] T006 [US1] `$DU --only utils_encoding --only utils_http $FILES`. Esperado: 13 arquivos. Ainda sem commit.
- [X] T007 [US1] R3.2 e R3.3, no mesmo commit de T006:
  - as três chamadas dentro de f-strings que o fixer não reescreve: `urlquote(redirect_url)` para `quote(redirect_url)` em `temba/orgs/views.py:501`; `urlquote(request.path)` para `quote(request.path)` em `temba/utils/views.py:249`; `urlquote_plus(search)` para `quote_plus(search)` em `temba/contacts/views.py` (por volta da linha 1214);
  - `allowed_hosts=` nomeado em `url_has_allowed_host_and_scheme(redirect, allowed_hosts=self.request.get_host())`, em `temba/contacts/views.py` e `temba/msgs/views.py`.

  Depois:
  - `./code_check.py`, sem nenhum F821;
  - `manage.py test temba.channels temba.contacts temba.orgs temba.flows temba.msgs temba.utils temba.tests --keepdb`;
  - commit `refactor: replace removed encoding and http utils`.

### Trocas manuais (R3)

- [X] T008 [US1] `is_ajax` e `django.utils.timezone.utc`:
  - `temba/orgs/views.py:3597`: `request.is_ajax()` passa a `request.headers.get("x-requested-with") == "XMLHttpRequest"`;
  - `temba/api/v2/views.py:5898-5899`: `dt_timezone.utc`, com `from datetime import timedelta, timezone as dt_timezone`;
  - `temba/channels/tests.py:2147` e `:2152`: `dt_timezone.utc`, com `timezone as dt_timezone` no import de `datetime`;
  - `temba/api/v2/internals/contacts/views.py:697-708` e `tests.py:2134-2135`: `dt.timezone.utc`;
  - R3.5: retirar `from django.utils import timezone`, que fica sem uso em `temba/api/v2/internals/contacts/tests.py`.

  Depois:
  - `./code_check.py`;
  - `manage.py test temba.orgs temba.api temba.channels --keepdb`;
  - commit `refactor: replace is_ajax and timezone.utc`.
- [X] T009 [US1] Com os dois comandos de inventário da spec vazios, criar `temba/tests/tests_removed_in_django40.py` (AC-3, Principle V):
  - classe `RemovedDjango40ApiInventoryTest(django.test.TestCase)`, a mesma base de `temba/tests/tests_middleware.py`;
  - o teste varre `temba/**/*.py`, aplica os dois critérios da seção "Inventário" e falha listando `arquivo:linha`;
  - os padrões são montados por concatenação, para o próprio arquivo não casar com a busca;
  - `poetry run python manage.py test temba.tests.tests_removed_in_django40 --keepdb` passa, e os dois `rg` continuam vazios;
  - commit `test: fail if removed django 4.0 apis remain`.

  Se algum `rg` ainda devolver linha, corrigir no commit do fixer correspondente (`git commit --fixup`) antes de criar o teste.

### Filtro de avisos (FR-004, D-2)

- [X] T010 [US1] Em `temba/settings_common.py`:
  - acrescentar `import warnings` no bloco da biblioteca padrão e `from django.utils.deprecation import RemovedInDjango40Warning` antes do import de `translation`;
  - no primeiro bloco `if TESTING:` (linha 40), depois de `DEBUG = False`, acrescentar o comentário `# installed here, not in the test runner, because models and urls emit these warnings during django.setup()` e `warnings.filterwarnings("error", category=RemovedInDjango40Warning, module=r"temba\.")`, como em [plan.md](plan.md), "Filtro da FR-004 (D-2)".

  Só depois de T009, porque antes disso o próprio `settings_common.py` e os models quebrariam o `django.setup()`. Depois:
  - `./code_check.py`;
  - suíte completa;
  - commit `test: fail on django 4.0 removal warnings`.
- [X] T011 [US1] Prova manual do cenário 2 da US1, sem commit ([quickstart.md](quickstart.md), "Filtro de avisos"):
  1. Acrescentar `from django.utils.translation import ugettext_lazy` e `_PROBE = ugettext_lazy("x")` no fim de `temba/utils/text.py`.
  2. `poetry run python manage.py test temba.utils.tests.InitTest --keepdb` falha no `django.setup()` com `RemovedInDjango40Warning`.
  3. Reverter com `git checkout -- temba/utils/text.py`, rodar de novo (passa) e conferir que `git status` não lista `temba/utils/text.py`.

**Checkpoint**: seis commits; inventário vazio; `RemovedDjango40ApiInventoryTest` verde; suíte completa verde com o filtro.

---

## Phase 3: Polish & Cross-Cutting Concerns

- [X] T012 Changelog (FR-006): em `WENI-CHANGELOG.md`, acima do topo de `origin/main` (hoje `3.115.5`), criar `3.115.6`, `----------` e `* chore: prepare for Django 4.2 by replacing APIs removed in Django 4.0 (stage 0)`, com uma linha em branco antes do cabeçalho seguinte. Se `3.115.6` já existir em `main` no momento do commit, usar a versão seguinte. Commit `docs: add django upgrade entry to changelog`.
- [X] T013 Fechamento da 025 (FR-007, T024 da 025):
  - em `specs/024-django-5-2-upgrade/spec.md`, a célula de status da linha da 025 na tabela "Etapas e specs filhas" passa de `plan e tasks prontos` para `em main desde 2026-12-03`;
  - em `specs/025-django-upgrade-stage0/spec.md`, `**Status**: Draft` passa a `**Status**: Implemented`;
  - commit `docs: close spec 025 and plan spec 026`, junto com os documentos desta spec ainda não commitados e os ponteiros `.specify/feature.json` e `.cursor/rules/specify-rules.mdc`.
- [X] T014 Guardas do [quickstart.md](quickstart.md), todas contra `$BASE`:
  - gates e a guarda de `pragma`, `skip`, `expectedFailure` e `noqa`;
  - inventário e `temba.tests.tests_removed_in_django40`;
  - guarda de diff com os arquivos untracked;
  - `git diff "$BASE" -- temba/utils/tests.py` vazio;
  - rotas, redirects e `locale/`;
  - o `awk` do primeiro bloco `if TESTING:`;
  - changelog e fechamento da 025.

  Todas com o resultado esperado. Registrar o resultado de cada uma para a descrição do PR.
- [X] T015 Medida final do diff (Principle I, FR-008): `git diff --shortstat "$BASE" -- . ':(exclude)poetry.lock' ':(exclude)locale/*/LC_MESSAGES/*.mo'`, com tudo commitado, inclusive o teste de T009. Abaixo de 2.000, a constitution não contém a exceção da D-3. Em 2.000 ou mais, executar T019 antes de T016. A estimativa vigente está em R7.
- [ ] T019 Só se T015 der 2.000 ou mais (FR-008, D-3). Abaixo disso, não editar `.specify/memory/constitution.md`.
  - No Principle I, depois do parágrafo do teto de 2.000, gravar verbatim o parágrafo citado na D-3.
  - No Sync Impact Report: `3.2.0 → 3.3.0`, bump MINOR. Motivo: a exceção deste PR amplia o Principle I e não redefine a regra dos demais PRs.
  - Rodapé: `Version: 3.3.0` e `Last Amended` na data do commit.
  - Commit `docs: record principle I size exception`.
  - A guarda de diff do quickstart passa a permitir `.specify/memory/constitution.md`.
- [X] T016 Escrever no chat o texto da descrição do PR, sem push e sem abrir o PR. O texto cobre:
  - ciclo SDD Full e spec `specs/026-django-upgrade-stage0-removed-apis/`, filha da 024;
  - o que entra, por commit;
  - AC-1 a AC-5 e FR-001 a FR-008, com a verificação de cada um;
  - `django-upgrade` 1.33.0 via `uvx`, fora do `pyproject.toml`;
  - commit base, contagens do inventário e tamanho medido em T015;
  - sem migration; bullet `chore:` no changelog;
  - falhas de ambiente de T001;
  - o achado de `{% ifequal %}` fora do escopo ([research.md](research.md) R8);
  - rollout com o smoke da FR-020 da 024 em staging nos três ambientes, depois produção;
  - rollback: reverter os commits do PR e refazer o deploy.

**Checkpoint**: oito commits (nove se T019 rodar), guardas verdes e texto do PR pronto.

---

## Phase 4: Fechamento (não executar agora)

- [ ] T017 Push, PR e merge depois do CI verde nos quatro grupos e do review aprovado. Deploy em staging nos três ambientes com o smoke da FR-020 da 024 (FastAPI, consumer RabbitMQ, Celery worker e beat), depois em produção.
- [ ] T018 Depois do deploy em produção e da semana de observação de SC-003:
  - a linha da 026 na tabela "Etapas e specs filhas" de `specs/024-django-5-2-upgrade/spec.md` passa a `em produção desde AAAA-MM-DD`;
  - o `Status` de `specs/026-django-upgrade-stage0-removed-apis/spec.md` passa a `Implemented`;
  - essa atualização entra no PR da 027 ou da 028, a que for a seguinte.

---

## Dependencies & Execution Order

- **Phase 1**: T001 primeiro; T002 em paralelo.
- **Phase 2**, em sequência:
  - T003;
  - T004 e T005, um commit;
  - T006 e T007, um commit;
  - T008, T009, T010 e T011.
  - O filtro (T010) só entra com o inventário vazio (T009).
- **Phase 3**: depende da Phase 2. T012 e T013 em sequência (cada uma é um commit), depois T014 e T015. T019 só se T015 der 2.000 ou mais; T016 vem em seguida.
- **Phase 4**: depende do merge; não faz parte desta execução.

### Parallel Opportunities

- T001 e T002.
- Na Phase 2, nenhuma: cada commit parte do anterior, e T008 toca arquivos já tocados por T003.

---

## Implementation Strategy

1. Phase 1, depois Phase 2 até o checkpoint. Parar e validar: teste do AC-3 verde, inventário vazio e suíte verde com o filtro (MVP).
2. Phase 3, terminando com o texto do PR no chat.
3. Phase 4, só quando o dono da spec pedir.

## Notes

- Em conflito de rebase, descartar o próprio lado no arquivo, rebasear e rodar de novo o fixer daquele commit (R5). Antes do merge, rodar de novo o teste de T009 e refazer T015 sobre `origin/main` atualizado.
- Nenhuma alteração de prova (T011) entra em commit.
