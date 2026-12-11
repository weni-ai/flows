# Engineering Spec: etapa 0 do upgrade do Django, parte 2 — APIs removidas no Django 4.0 e filtro de avisos

**Repository**: weni-ai/flows — backend

**Feature Branch**: `refactor/django-upgrade-026-removed-apis`

**Numeração**: O número 026 já está em `specs/026-events-error-hardening` em `main`. Esta spec mantém o 026 e o nome completo da pasta `026-django-upgrade-stage0-removed-apis`, como já aconteceu com 019 e 023, e não renumera 026, 027 nem 028, porque a 024 e a 025 citam esses nomes.

**Created**: 2026-11-27

**Status**: Draft

**Input**: Segunda das quatro specs da etapa 0 da spec guarda-chuva [024-django-5-2-upgrade](../024-django-5-2-upgrade/spec.md): trocar, ainda no Django 3.2, as APIs que o Django 4.0 remove pelos equivalentes que já existem no 3.2, e fazer a suíte falhar quando um código de `temba/` voltar a usá-las.

**Cycle**: SDD Full, porque a mudança passa por vários apps de `temba/`. O retrato de 2026-11-27 contava cerca de 211 arquivos; o plano refaz essa contagem sobre `origin/main` atual. A [025](../025-django-upgrade-stage0/spec.md) está em `main` desde 2026-12-03 (PR #935), então a pré-condição está cumprida e o `/speckit-plan` parte desse código. A pesquisa já feita está em [research.md](research.md). Os demais gatilhos não se aplicam: sem migration, sem dependência, sem contrato público alterado, sem Courier ou Mailroom e sem tipo de canal.

## Origin Without Product Spec

- Product Spec: none
- Contexto: etapa 0 da spec 024 (D-2). Esta spec cobre as FR-006 e FR-019 da 024. As demais FR da etapa 0 ficam nas specs 025, 027 e 028.
- Problem: O código de `temba/` usa APIs que o Django 4.0 remove (`ugettext*`, `django.conf.urls.url`, `force_text`, `urlquote*`, `is_safe_url`, `is_ajax` e `django.utils.timezone.utc`). Enquanto elas existirem, a etapa 1 da 024 (Django 4.2) não sobe, e nada impede que um código novo volte a usá-las.
- Acceptance criteria:
  - AC-1: Nenhum módulo `temba.*` emite `RemovedInDjango40Warning` durante a suíte completa. Teste: o filtro da FR-004 transforma o aviso em erro, e os quatro grupos do CI ficam verdes.
  - AC-2: O comportamento de runtime não muda. Teste: a suíte atual passa sem alteração de asserção, e o `TimezoneParityTest` e o `HamlTemplatesCompileTest` da 025 passam sem nenhuma alteração.
  - AC-3: Nenhum uso das APIs da FR-001 sobra em `temba/`. Teste: `temba.tests.tests_removed_in_django40.RemovedDjango40ApiInventoryTest` (grupo `others` do CI). Ele varre `temba/**/*.py` com os dois critérios da seção "Inventário" e falha se sobrar linha. O segundo pega `django.utils.timezone.utc`, que no Django 3.2 não emite aviso e escapa do filtro da FR-004. Os comandos de `rg` da mesma seção continuam como guarda do PR.
  - AC-4: Os quatro grupos de `.github/workflows/ci.yml` ficam verdes, sem nenhum teste pulado e sem nenhum `# pragma: no cover` novo.
  - AC-5: `./code_check.py` termina limpo, inclusive `makemigrations --check`.

## Clarifications

### Session 2026-12-11

- Q: A feature branch é a sugestão `refactor/django-removed-apis` ou a branch já criada? → A: `refactor/django-upgrade-026-removed-apis`.
- Q: `specs/026-events-error-hardening` já ocupa o número 026 em `main`. Renumerar esta spec e as 027 e 028? → A: Manter o 026 e o nome completo da pasta `026-django-upgrade-stage0-removed-apis`, como já aconteceu com 019 e 023. Não renumerar 026, 027 nem 028, porque a 024 e a 025 citam esses nomes.
- Q: Os números do inventário (211 arquivos e as dez linhas de `timezone.utc`) valem para o PR? → A: São do commit `9bb192176`. O plano refaz o inventário sobre `origin/main` atual.
- Q: A 025 está em `main` desde 2026-12-03 (PR #935). O que este PR faz com a T024 dela? → A: Atualiza a linha da 025 na tabela "Etapas e specs filhas" da 024 para `em main desde 2026-12-03` e o Status da 025 para `Implemented`.
- Q: Se o diff desta spec passar de 2.000 linhas alteradas, como a spec trata o caso? → A: Um único PR desta spec, mesmo acima de 2.000, com a exceção ao Principle I escrita na constitution.

## Inventário (commit `9bb192176`, 2026-11-27)

| Troca | Onde | Equivalência no Django 3.2 |
|-------|------|----------------------------|
| `ugettext`, `ugettext_lazy`, `ugettext_noop` → `gettext*`; `ungettext*` → `ngettext*` | 189 arquivos (`rg -l '\bugettext\w*\|\bungettext\w*' temba`) | Alias direto. Os `msgid` não mudam, então `locale/` não muda. |
| `django.conf.urls.url` → `re_path` (ou `path`, quando o regex é literal) | 28 arquivos: `temba/urls.py`, os `urls.py` de `api`, `api/v2`, `api/v2/internals/media`, `assets`, `channels`, `classifiers`, `dashboard`, `externals`, `flows`, `ivr`, `orgs`, `public`, `request_logs` e `tickets`; `channels/models.py`, `classifiers/models.py`, `tickets/models.py`; os `type.py` de `dialog360`, `email`, `facebookapp`, `plivo`, `twilio`, `vonage`, `whatsapp`, `dtone`, `freshchat` e `zendesk` | `url` é alias de `re_path`. |
| `force_text` → `force_str` | `channels/views.py`, `orgs/views.py`, `contacts/search/mailroom.py`, `flows/views.py`, `flows/tests.py`, `utils/text.py`, `utils/cache.py`, `tests/requests.py` | Alias direto. |
| `urlquote` → `urllib.parse.quote`; `urlquote_plus` → `quote_plus`; `urlunquote` → `unquote` | `channels/models.py`, `orgs/views.py`, `utils/views.py`, `contacts/views.py`, `msgs/views.py`, `utils/management/commands/perf_test.py` | Mesma função, com os mesmos `safe` padrão (`"/"` para `quote` e `""` para `quote_plus`). |
| `is_safe_url(url, host)` → `url_has_allowed_host_and_scheme(url, allowed_hosts=host)` | `contacts/views.py:32` e `:753`; `msgs/views.py:22` e `:622` | `is_safe_url` só delega para a nova. |
| `request.is_ajax()` → `request.headers.get("x-requested-with") == "XMLHttpRequest"` | `orgs/views.py:3597` | Mesma checagem que o Django faz. |
| `django.utils.timezone.utc` → `datetime.timezone.utc` | `api/v2/views.py:5894-5895`; `api/v2/internals/contacts/views.py:697-708`; `api/v2/internals/contacts/tests.py:2134-2135`; `channels/tests.py:2147` e `:2152` | Mesmo instante e mesma saída de `isoformat()` (`+00:00`). `make_aware` aceita os dois. |

Comandos para reabrir o inventário. Os números citados aqui (211 arquivos no primeiro comando e as dez linhas de `timezone.utc` no segundo) são o resultado no commit `9bb192176` (2026-11-27), não o de `origin/main` atual. O plano refaz os dois comandos sobre `origin/main` atual e usa esse resultado como a lista de arquivos do PR. Depois das trocas, os dois MUST voltar vazios:

```sh
rg -n -t py -e '\bugettext\w*' -e '\bungettext\w*' -e '\bforce_text\b' -e 'django\.conf\.urls import .*\burl\b' \
   -e '\burlquote' -e '\burlunquote\b' -e 'is_safe_url' -e '\.is_ajax\(' -e 'django\.utils\.timezone\.utc' temba
rg -n '(^|[^.\w])timezone\.utc\b' $(rg -l -t py '^from django\.utils import (.*\b)?timezone\b' temba)
```

- O primeiro procura só o nome `url` nos imports de `django.conf.urls`. O `include` desse módulo continua existindo no Django 4.x e 5.x, e a FR-001 não o proíbe.
- O segundo só olha os arquivos em que o nome `timezone` é o `django.utils.timezone`. Nos demais, `timezone.utc` já é o `datetime.timezone.utc` (por exemplo `api/v2/services/events.py` e `utils/datalake/`). O padrão também ignora `dt_timezone.utc` e `dt.timezone.utc`, que são as formas de destino.

## Decisões de implementação

### D-1: trocas mecânicas com `django-upgrade`, sem nova dependência

As trocas da tabela, menos as duas últimas linhas, são feitas com a ferramenta [`django-upgrade`](https://github.com/adamchainz/django-upgrade) (`--target-version 3.2`), rodada com `uvx` ou `pipx` só com os fixers do inventário, e o que ela não cobrir ou errar é feito à mão ([research.md](research.md) R2 e R3). A ferramenta não entra no `pyproject.toml`. O resultado passa por `./code_check.py` (Black e isort).

Alternativa rejeitada: `sed` em massa. Não entende imports, quebra linhas com mais de um nome importado e exige mais revisão manual.

### D-2: filtro de avisos instalado antes do `django.setup()`

No bloco `if TESTING:` de `temba/settings_common.py` (linha 40) entra `warnings.filterwarnings("error", category=RemovedInDjango40Warning, module=r"temba\.")`. Parte dos avisos é emitida na importação de models e URLs, ainda durante o `django.setup()`, então o filtro não pode ficar no `TembaTestRunner`. A opção `-W` da linha de comando também não serve: o campo de módulo dela exige o nome completo do módulo. O filtro vale só para avisos atribuídos a módulos `temba.*`. Avisos emitidos por smartmin, `weni-rp-apps` e outras bibliotecas não viram erro.

O filtro entra depois das trocas, porque o próprio `settings_common.py` usa `ugettext_lazy` hoje.

### D-3: um único PR; exceção na constitution se passar de 2.000 linhas

Esta spec é entregue em exatamente um PR, com review aprovado e `.github/workflows/ci.yml` verde. O plano mede esse diff sobre `origin/main`: adições mais remoções, documentos inclusos. Só `poetry.lock` e `locale/*/LC_MESSAGES/*.mo` ficam de fora. Migrations e `.po` contam; esta mudança não introduz nenhum dos dois.

Abaixo de 2.000 linhas, `.specify/memory/constitution.md` permanece como está.

Se a conta não ficar abaixo de 2.000, o PR continua sendo este único. Ele grava no Principle I a exceção abaixo, em inglês, e o Sync Impact Report registra um bump MINOR pelo processo de emenda da constitution. A tabela "Etapas e specs filhas" da 024 conserva as linhas atuais de 026, 027 e 028.

> Exception: the pull request that delivers `specs/026-django-upgrade-stage0-removed-apis` MAY exceed 2,000 changed lines. The edit is a mechanical, behavior-preserving replacement with APIs that already exist on Django 3.2. Splitting it into more than one pull request would require additional child specs and a change to the "Etapas e specs filhas" table in `specs/024-django-5-2-upgrade` (FR-001 of that spec).

Alternativa rejeitada: abrir mais de um PR para este trabalho, com specs filhas novas ou com vários PRs desta mesma spec.

## Escopo neste repositório

**Muda**:

- Os arquivos que o plano listar ao refazer o inventário sobre `origin/main` atual. A tabela "Inventário" é o retrato do commit `9bb192176`.
- `temba/settings_common.py`: as trocas da linha 13 e o filtro de avisos no bloco `if TESTING:`.
- `temba/tests/tests_removed_in_django40.py`: teste novo do AC-3. `temba/utils/tests.py` não entra nele.
- `WENI-CHANGELOG.md`: um bullet `chore` sob a próxima versão.
- `specs/024-django-5-2-upgrade/spec.md`: o status da linha da 025 na tabela "Etapas e specs filhas" passa a `em main desde 2026-12-03` (T024 da 025).
- `specs/025-django-upgrade-stage0/spec.md`: o campo `Status` passa a `Implemented`.
- `.specify/memory/constitution.md`: só quando o diff deste PR não fica abaixo de 2.000 linhas alteradas. Nesse caso o Principle I recebe a exceção da D-3, e o Sync Impact Report registra um bump MINOR.

**Não muda**:

- `pyproject.toml` e `poetry.lock` (nenhuma dependência).
- Nenhum `msgid` de `locale/`.
- Nenhuma migration.
- Os testes da 025 (`TimezoneParityTest` e `HamlTemplatesCompileTest`).
- O logout e o `smartmin.csv_imports` (specs 027 e 028).
- O uso de `pytz`, `index_together`, `assertFormError`, `DEFAULT_FILE_STORAGE` e `USE_L10N` (etapas 1 a 3 da 024).
- Os dois `re_path` que já existem (`channels/types/instagram/type.py` e `channels/types/whatsapp_cloud/type.py`).

## User Scenarios & Testing *(mandatory)*

Quem usa esta mudança: os usuários do Flows, que não podem perceber diferença; e os desenvolvedores da etapa 1, que precisam de um código sem APIs removidas.

### User Story 1 - Código sem APIs removidas no Django 4.0 (Priority: P1)

Um desenvolvedor roda a suíte e nenhum código de `temba/` usa API que o Django 4.0 remove. Um uso novo quebra o teste na hora.

**Why this priority**: É o grosso da etapa 0 e reduz o diff da etapa 1.

**Independent Test**: CI verde com o filtro da FR-004 ativo, e os testes da 025 sem alteração.

**Acceptance Scenarios**:

1. **Given** o filtro de avisos ativo, **When** a suíte completa roda, **Then** nenhum `RemovedInDjango40Warning` é emitido por `temba.*`.
2. **Given** um desenvolvedor que acrescenta `from django.utils.translation import ugettext_lazy` num módulo `temba.*`, **When** a suíte roda, **Then** ela falha com o aviso convertido em erro.
3. **Given** um redirect para outro host em `contacts/views.py` ou `msgs/views.py`, **When** a view valida o destino, **Then** o redirect continua recusado, como hoje.
4. **Given** a rota pública `templates/translations/<id>` da API v2, **When** recebe uma requisição, **Then** a view recebe o mesmo kwarg de hoje (texto casado por `\d+`).

### Edge Cases

- **`url()` com regex que não vira `path`**: fica `re_path` com o mesmo regex. A conversão para `path` só acontece quando o regex é literal, para não mudar o casamento de URL nem o tipo do kwarg (FR-005).
- **`ugettext` usado com outro nome** (`from django.utils.translation import ugettext as _`): o alias muda e o nome local `_` continua o mesmo.
- **Chamada dentro de f-string**: a ferramenta reescreve o import mas não a chamada dentro da f-string, o que deixaria um nome indefinido. Essas chamadas são corrigidas à mão ([research.md](research.md) R3).
- **Código novo com API removida aberto em paralelo**: depois do merge, o filtro quebra o CI de quem introduzir o uso, que é o comportamento pedido (cenário 2).
- **Diff de 2.000 linhas ou mais**: o PR permanece o único desta spec. A exceção da D-3 entra no Principle I neste mesmo PR. A tabela "Etapas e specs filhas" da 024 conserva as linhas atuais de 026, 027 e 028.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O código de `temba/` MUST deixar de usar `ugettext*`, `ungettext*`, `force_text`, `django.conf.urls.url`, `urlquote`, `urlquote_plus`, `urlunquote`, `is_safe_url`, `request.is_ajax()` e `django.utils.timezone.utc` (024 FR-006).
- **FR-002**: As trocas da FR-001 MUST NOT alterar comportamento. Nenhuma asserção de teste existente MUST mudar, exceto o nome importado nos próprios arquivos de teste.
- **FR-003**: Nenhum `msgid` de `locale/` MUST mudar.
- **FR-004**: Toda execução de teste MUST transformar em erro os `RemovedInDjango40Warning` atribuídos a módulos `temba.*`, com o filtro instalado no bloco `if TESTING:` de `temba/settings_common.py` (024 FR-019, D-2).
- **FR-005**: Uma rota MUST virar `path` só quando o regex é literal. As demais ficam `re_path` com o mesmo regex, sem conversor (`<int:...>`, `<uuid:...>`), para que nenhum endpoint mude o casamento nem o tipo do kwarg (024 FR-002).
- **FR-006**: `WENI-CHANGELOG.md` MUST ganhar, sob a próxima versão, um bullet `chore:` que cite a preparação para o Django 4.2 (troca das APIs que o Django 4.0 remove).
- **FR-007**: Este PR MUST atualizar o status da linha da 025 na tabela "Etapas e specs filhas" de `specs/024-django-5-2-upgrade/spec.md` para `em main desde 2026-12-03` e o `Status` de `specs/025-django-upgrade-stage0/spec.md` para `Implemented` (T024 da 025).
- **FR-008**: Esta spec MUST ser entregue em exatamente um PR. Se o diff desse PR não ficar abaixo de 2.000 linhas alteradas (adições mais remoções; documentos contam; ficam de fora só `poetry.lock` e `locale/*/LC_MESSAGES/*.mo`), o mesmo PR MUST gravar no Principle I de `.specify/memory/constitution.md` a exceção verbatim da D-3, e o Sync Impact Report MUST registrar um bump MINOR. Abaixo do teto, essa exceção MUST NOT entrar na constitution. A tabela "Etapas e specs filhas" da 024 MUST conservar as linhas atuais de 026, 027 e 028.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Zero `RemovedInDjango40Warning` de `temba.*` na suíte completa.
- **SC-002**: Os quatro grupos do CI verdes, com zero testes pulados e zero `# pragma: no cover` novos.
- **SC-003**: Na semana seguinte ao deploy, a taxa de 5xx e de eventos novos no Sentry fica no máximo 10% acima da média das 4 semanas anteriores (024 SC-003).

## Peak Load (Principle XII)

Não se aplica. As trocas não mudam o caminho executado: cada nome removido é alias ou delegação direta do novo. O filtro de avisos só existe em teste. Nenhum estado novo é introduzido.

## Assumptions

- A [025](../025-django-upgrade-stage0/spec.md) está em `main` desde 2026-12-03 (PR #935). A pré-condição desta spec está cumprida, e os testes dela são a rede de segurança das trocas (AC-2). O fechamento da T024 da 025 entra neste PR (FR-007).
- `django-upgrade` é usado só como ferramenta local, sem entrar no `pyproject.toml`, o que o Principle II permite, porque não é dependência do projeto.
- Os 211 arquivos e as dez linhas de `timezone.utc` são o inventário do commit `9bb192176`. O plano refaz a contagem sobre `origin/main` atual. Se essa recontagem ainda for grande, conflitos de rebase com PRs em andamento continuam prováveis, e o plano define como resolvê-los sem revisão manual linha a linha ([research.md](research.md) R5). O tamanho do diff não divide esta spec (D-3, FR-008).

## Test Strategy

**Testes novos**: `RemovedDjango40ApiInventoryTest` em `temba/tests/tests_removed_in_django40.py` (AC-3, Principle V). A base é `django.test.TestCase`, a mesma de `temba/tests/tests_middleware.py`. O filtro da FR-004 e os testes da 025 protegem o comportamento.

**Testes existentes que fecham os critérios**: a suíte completa (AC-1, AC-2 e AC-4), em especial `temba.utils.tests.TimezoneParityTest` e `HamlTemplatesCompileTest` (025, sem alteração), `temba.contacts` e `temba.msgs` (redirects com `url_has_allowed_host_and_scheme`), `temba.api` (rotas e payloads), `temba.api.v2.internals.contacts` (datas em UTC) e `temba.channels`.

**Verificações do PR**:

| Verificação | Cobre |
|-------------|-------|
| `RemovedDjango40ApiInventoryTest` verde; os dois comandos de inventário vazios | AC-3, FR-001 |
| O diff de `WENI-CHANGELOG.md` tem um bullet `* chore:` sob a próxima versão, citando a preparação para o Django 4.2 | FR-006 |
| `git diff "$BASE" --stat -- locale` vazio, com `BASE=$(git merge-base origin/main HEAD)` | FR-003 |
| `git diff "$BASE" -U0 -- temba \| rg '^\+.*<(int\|uuid\|slug\|str\|path):'` vazio | FR-005 |
| `git diff "$BASE" -- temba/utils/tests.py` vazio | AC-2 |
| Guarda de diff do [quickstart.md](quickstart.md): nenhum arquivo fora do inventário recalculado sobre o merge-base e dos documentos citados | XVI |
| O status da linha da 025 na tabela "Etapas e specs filhas" da 024 é `em main desde 2026-12-03`, e o `Status` da 025 é `Implemented` | FR-007 |
| Abaixo de 2.000 linhas alteradas (adições mais remoções, sem `poetry.lock` e sem `*.mo`), a constitution não contém a exceção da D-3. Em 2.000 ou mais, o Principle I contém essa exceção verbatim e o Sync Impact Report registra um bump MINOR. As linhas de 026, 027 e 028 na tabela da 024 seguem as atuais | FR-008 |
| Verificação manual do cenário 2 da US1 (uso novo de `ugettext_lazy` quebra o `django.setup()` dos testes), sem commitar | FR-004 |

**Comandos**:

```sh
poetry run coverage run manage.py test --keepdb --noinput
poetry run python manage.py makemigrations --check --dry-run
./code_check.py
```

## Rollout and Rollback

Deploy em staging nos três ambientes, com o smoke da FR-020 da 024 (FastAPI, consumer RabbitMQ, Celery worker e beat), e depois em produção. Não há migration. O rollback é reverter os commits do PR e refazer o deploy.

## Constitution Alignment

Revisão no nível da spec, contra a constitution 3.2.0 (Principles I a XXI). O Constitution Check formal fica no `plan.md`. O preset `vtex-cx-engineering` não está instalado (TODO SPECKIT_PRESET), por isso esta seção e a Test Strategy foram escritas à mão.

| Princípio | Como esta mudança cumpre |
|-----------|--------------------------|
| I. Version Control and Review | Um único PR, com review aprovado, `.github/workflows/ci.yml` verde e spec própria (024 FR-001). O teto é 2.000 linhas alteradas (adições mais remoções; documentos contam; só `poetry.lock` e `locale/*/LC_MESSAGES/*.mo` ficam de fora). Se o plano mostrar que esse PR não fica abaixo do teto, a exceção da D-3 entra no Principle I neste mesmo PR, com bump MINOR no Sync Impact Report (FR-008). |
| II. Security and Secrets | Nenhuma dependência nova (`django-upgrade` só como ferramenta local). |
| III. Observability | Não se aplica: nenhum log ou métrica muda, e nenhum `except` novo engole erro. |
| IV. Versioned Contracts | Nenhum contrato DRF, FastAPI, Courier ou RabbitMQ muda (FR-005). Sem migration (XXI). |
| V. Specification Traceability | Abre com `## Origin Without Product Spec`, cita a 024 como contexto, e cada AC aponta para um teste ou verificação. |
| VI. No Silent Divergence | Não se aplica: não há Product Spec. As FR-006 e FR-019 da 024 estão cobertas pelas FR-001 e FR-004. |
| VII. Commit Messages | Por exemplo: `refactor: replace ugettext with gettext`, `refactor: replace url with path and re_path`, `test: fail on django 4.0 removal warnings`. |
| VIII. Changelog Maintenance | Um bullet `chore` (FR-006). |
| IX. Never Trust the Client | Nenhuma entrada externa nova. O redirect segue a mesma checagem de hoje (US1, cenário 3), com `url_has_allowed_host_and_scheme`. |
| X. Fail Gracefully and Predictably | Não se aplica: nenhuma escrita em várias etapas e nenhuma chamada externa muda. |
| XI. Bounded Retry Over REST | Não se aplica. |
| XII. Scalability and Peak Load | Nenhuma query, cache, processo ou estado novo. Peak Load não se aplica, com o motivo na seção própria. |
| XIII. Diagnosable Errors | Não muda o que vai para o Sentry. |
| XIV. Tests Exercise Flows | A suíte inteira roda com o filtro, o `RemovedDjango40ApiInventoryTest` fecha o AC-3 e os testes de fluxo da 025 protegem fuso e templates. Nenhum teste é pulado e nenhum `# pragma: no cover` novo (AC-4). |
| XV. Explicit Over Clever | Nenhum literal novo de domínio. O filtro nomeia a categoria `RemovedInDjango40Warning` (D-2). |
| XVI. Contained Changes | O inventário refeito pelo plano, o teste do AC-3, o filtro de avisos, o bullet do changelog, o fechamento da T024 da 025 (FR-007) e, se o diff passar de 2.000 linhas, a exceção no Principle I (D-3, T019). Fixers restritos aos quatro do inventário (D-1). |
| XVII. Explicit, Scoped Authorization | Não se aplica: nenhuma permissão, verbo HTTP, filtro de org ou worker muda. |
| XVIII. Code Clarity and Language | Código e identificadores ficam em inglês. Nenhum comentário novo que só repete o código; o motivo do filtro está em D-2. Sem código morto. |
| XIX. Proportional Design | Trocas diretas de alias, sem abstração nova. O filtro tem uma fonte só, em `temba/settings_common.py`. `django-upgrade` não entra no projeto. |
| XX. Verification Integrity | A suíte existente prova o comportamento. Nenhum teste pulado, nenhum `# pragma: no cover` e nenhum `# noqa` novo (AC-4). |
| XXI. Backward-Compatible Data Evolution | Não se aplica: sem migration e sem mudança de schema. |
