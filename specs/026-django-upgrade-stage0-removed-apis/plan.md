# Implementation Plan: etapa 0 do upgrade do Django, parte 2 — APIs removidas no Django 4.0 e filtro de avisos

**Branch**: `refactor/django-upgrade-026-removed-apis` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/026-django-upgrade-stage0-removed-apis/spec.md`

**Cycle**: SDD Full. Este plano detalha só o "como": requisitos, decisões D-1 a D-3 e escopo são os da spec.

**Tamanho**: a estimativa vigente de [research.md](research.md) R7 é 1.974 linhas alteradas, abaixo do teto de 2.000 do Principle I. Em 2026-12-11, o dono da spec decidiu manter um PR só, como dizem as D-3 e FR-008 ("Decisão: um PR").

## Summary

Trocar em `temba/` as APIs que o Django 4.0 remove pelos equivalentes do 3.2 e, por último, instalar o filtro que transforma em erro, nos testes, os `RemovedInDjango40Warning` atribuídos a `temba.*`:

- as trocas mecânicas são feitas pelo `django-upgrade` 1.33.0 (quatro fixers, sem entrar no `pyproject.toml`);
- as cinco correções manuais de [research.md](research.md) R3, o `is_ajax` e o `timezone.utc` são feitos à mão;
- o filtro entra por último.

Sem migration, sem dependência e sem contrato alterado.

## Technical Context

**Language/Version**: Python 3.11 (CI e Docker), `>=3.10,<3.12` no `pyproject.toml`.

**Primary Dependencies** (inalteradas, versões do `poetry.lock`): Django 3.2.25, smartmin 3.1.0, django-hamlpy 1.7.0. Ferramenta local, fora do projeto: `django-upgrade==1.33.0` via `uvx --python 3.11`.

**Storage**: PostgreSQL/PostGIS, sem mudança de schema e sem migration.

**Testing**: `TembaTest`, `poetry run coverage run manage.py test --keepdb --noinput`, os quatro grupos de `.github/workflows/ci.yml` (`api`, `channels`, `core` e `others`) e `./code_check.py` (Black 22.12, isort 4.3.21 e flake8 3.7.7).

**Target Platform**: web (gunicorn), Celery worker e beat, consumers RabbitMQ e FastAPI. Nenhum muda de comportamento.

**Project Type**: web-service (monolito Django `temba`).

**Performance Goals**: nenhum. Cada nome removido é alias ou delegação direta do novo.

**Constraints**:

- FR-002: nenhuma asserção de teste muda;
- FR-003: nenhum `msgid` de `locale/` muda;
- FR-005: nenhum conversor de rota;
- `git diff -- temba/utils/tests.py` vazio, porque os testes da 025 não mudam;
- AC-3: `temba/tests/tests_removed_in_django40.py`, fora de `temba/utils/tests.py`;
- nenhum teste pulado, `# pragma: no cover` ou `# noqa` novo;
- Principle I: teto de 2.000 linhas alteradas por PR.

**Scale/Scope**: 214 arquivos de código em `1e51a6cfa`, mais `temba/tests/tests_removed_in_django40.py`. São os 211 do primeiro comando de inventário, mais três que só têm `timezone.utc` ([research.md](research.md) R6). O código soma 910 linhas alteradas (R7) e o teste do AC-3 soma 55. Estimativa vigente do PR: 1.974.

### Peak Load (Principle XII)

Não se aplica. As trocas não mudam o caminho executado, e o filtro só existe em teste.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Antes da Phase 0 (constitution 3.2.0)

| Principle | Gate | Status |
|---|---|---|
| I. Version Control and Review | PR com review aprovado e CI verde; abaixo de 2.000 linhas alteradas (sem `poetry.lock` e sem `*.mo`) | PASS: estimativa vigente de 1.974 (R7); T019 grava a exceção da D-3 se a medição final chegar a 2.000 |
| II. Security and Secrets | sem segredo; sem dependência nova; `django-upgrade` só local | PASS |
| III. Observability | nenhum log muda; nenhum `except` novo | N/A |
| IV. Versioned Contracts | nenhuma rota muda de casamento nem de kwarg (FR-005, R3.1); sem migration | PASS |
| V. Specification Traceability | `## Origin Without Product Spec`; cada AC com verificação | PASS |
| VI. No Silent Divergence | sem Product Spec | N/A |
| VII. Commit Messages | Conventional Commits até 50 caracteres; um commit por fixer (R5) | PASS |
| VIII. Changelog Maintenance | bullet `* chore:` sob `3.115.6` (R5) | PASS |
| IX. Never Trust the Client | redirect validado igual; `allowed_hosts=` explícito (R3.3) | PASS |
| X. Fail Gracefully and Predictably | nenhuma escrita ou chamada externa muda | N/A |
| XI. Bounded Retry Over REST | nenhuma propagação muda | N/A |
| XII. Scalability and Peak Load | nenhum estado, query ou cache novo; Peak Load declarado | PASS |
| XIII. Diagnosable Errors | nada muda no Sentry | N/A |
| XIV. Tests Exercise Flows | suíte inteira com o filtro; testes da 025 sem alteração | PASS |
| XV. Explicit Over Clever | nenhum literal novo de domínio | PASS |
| XVI. Contained Changes | só o inventário, o filtro, o changelog e a FR-007; quatro fixers com `--only` (R2) | PASS |
| XVII. Explicit, Scoped Authorization | nenhuma permissão, verbo ou filtro de org muda | N/A |
| XVIII. Code Clarity and Language | código em inglês; um comentário de restrição no filtro | PASS |
| XIX. Proportional Design | troca de alias, sem abstração; filtro com fonte única | PASS |
| XX. Verification Integrity | sem `skip`, pragma ou `noqa` novo; o filtro não é silenciado | PASS |
| XXI. Backward-Compatible Data Evolution | sem migration | N/A |
| SDD Full | vários apps de `temba/` | PASS |

Nenhuma violação. Phase 0 liberada ([research.md](research.md) R6 a R8).

### Depois da Phase 1

| Principle | Verificação no desenho | Status |
|---|---|---|
| I | um PR; tamanho medido no [quickstart.md](quickstart.md) contra o merge-base, sem `poetry.lock` e sem `*.mo`; a exceção da D-3 só entra se der 2.000 ou mais | PASS |
| II | `django-upgrade` via `uvx`, fora do `pyproject.toml` e do `poetry.lock` | PASS |
| III | nenhum `except` nem log novo nas trocas | N/A |
| IV | rota `templates/translations` com o regex original (R3.1); guarda de conversores no quickstart | PASS |
| V | AC-1 a AC-5 com verificação no quickstart; FR-007 e FR-008 com checagem própria | PASS |
| VI | sem Product Spec | N/A |
| VII | oito commits atômicos, mensagens de até 50 caracteres; um nono só se T015 chegar a 2.000 (T019) | PASS |
| VIII | bullet `* chore:` sob `3.115.6`, verificado no quickstart | PASS |
| IX | `url_has_allowed_host_and_scheme(..., allowed_hosts=...)` nas duas views; testes de `temba.contacts` e `temba.msgs` | PASS |
| X, XI | nenhuma escrita, chamada externa ou propagação muda | N/A |
| XII | nenhuma query, cache ou processo novo | PASS |
| XIII | nada muda no Sentry | N/A |
| XIV | suíte inteira com o filtro; `RemovedDjango40ApiInventoryTest` fecha o AC-3; testes da 025 sem diff (`git diff "$BASE" -- temba/utils/tests.py` vazio) | PASS |
| XV | o filtro nomeia a categoria; nenhum literal de domínio novo | PASS |
| XVI | guarda de diff contra o merge-base, com o inventário recalculado e os arquivos untracked | PASS |
| XVII | nenhuma permissão, verbo, filtro de org ou worker muda | N/A |
| XVIII | um comentário em inglês com a restrição do filtro; sem código morto | PASS |
| XIX | alias por alias, sem helper novo; filtro em um só lugar | PASS |
| XX | o filtro converte avisos em erro, não os silencia; nenhum `skip`, pragma ou `noqa` novo (guarda no quickstart) | PASS |
| XXI | sem migration ([data-model.md](data-model.md)) | N/A |

Nenhuma violação.

## Inventário em `origin/main`

Commit `1e51a6cfa2204bd5671c1221b6bc60036285fa55` (2026-12-10, `chore: update changelog to version 3.115.5 ...`). Os dois comandos da seção "Inventário" da spec:

| Comando | `9bb192176` (spec) | `1e51a6cfa` (este plano) |
|---|---|---|
| Primeiro (APIs da FR-001) | 211 arquivos | 211 arquivos, 269 linhas |
| Segundo (`django.utils.timezone.utc`) | 10 linhas | 10 linhas; `api/v2/views.py` em 5898-5899 |

Detalhe por troca e os três arquivos fora do primeiro comando em [research.md](research.md) R6.

## Medição do tamanho

Feita antes do Constitution Check final, num worktree descartável fora do repositório ([research.md](research.md) R7):

| Parte | Linhas alteradas |
|---|---|
| Documentos e ponteiros contra `1e51a6cfa` | 1.001 |
| Código medido (214 arquivos) | 910 |
| `RemovedDjango40ApiInventoryTest` | 55 |
| Changelog e fechamento da 025 | 8 |
| **Total vigente** | **1.974** |

A proposta de divisão, superada, usou 1.757 a 1.927. A estimativa vigente é 1.974 (R7).

## Filtro da FR-004 (D-2)

**Onde**: `temba/settings_common.py`, no primeiro bloco `if TESTING:`, linha 40 em `1e51a6cfa`, logo depois de `DEBUG = False`. O arquivo tem outros dois blocos `if TESTING:`, nas linhas 223 (context processor) e 1223 (compressor). O filtro não entra neles, porque precisa estar instalado antes de qualquer import de app.

```python
import warnings                                                   # bloco da biblioteca padrão
from django.utils.deprecation import RemovedInDjango40Warning     # bloco do Django, antes de translation

if TESTING:
    PASSWORD_HASHERS = ("django.contrib.auth.hashers.MD5PasswordHasher",)
    DEBUG = False
    # installed here, not in the test runner, because models and urls emit these warnings during django.setup()
    warnings.filterwarnings("error", category=RemovedInDjango40Warning, module=r"temba\.")
```

São quatro linhas, já conferidas pelo isort e pelo Black no worktree.

**Por que vale no CI e não fora dele**: `TESTING = sys.argv[1:2] == ["test"]`. O CI roda `poetry run coverage run manage.py test ...`, e o `sys.argv` do `manage.py` começa por `test`. Além disso, `temba.settings_ci` importa `temba.settings`, que é link para `settings.py.dev` e importa `settings_common`. Em `runserver`, `compress`, Celery e produção, `TESTING` é falso.

**Por que `module=r"temba\."` pega o que importa**: os avisos das APIs da FR-001 usam `stacklevel=2` e por isso são atribuídos ao módulo que chama a API ([research.md](research.md) R4). Já os avisos de smartmin, `weni.*` e `mozilla_django_oidc` não viram erro, e as fontes do próprio Django sem `stacklevel` também não (R8).

**Por que entra só depois das trocas**: com o filtro ativo, todo `ugettext*`, `url()`, `force_text`, `urlquote*` ou `is_safe_url` chamado por `temba.*` vira exceção já na importação.

- O primeiro deles é o próprio `settings_common.py` (linha 13, `ugettext_lazy`), seguido pelos models e `urls.py` carregados no `django.setup()`.
- Instalado antes das trocas, o filtro derruba o `django.setup()` dos testes, e nenhum commit intermediário teria a suíte verde.
- No commit do filtro, depois do teste do AC-3, ele trava um estado que já está limpo. No worktree, os 923 módulos `temba.*` fora das migrations importam sem erro com o filtro, e um `ugettext_lazy` novo quebra a carga (R8).

## Commits

Oito commits, todos com até 50 caracteres ([research.md](research.md) R5). O nono, da T019, só entra se a medição chegar a 2.000:

| # | Mensagem | Conteúdo |
|---|---|---|
| 1 | `refactor: replace ugettext with gettext` | `utils_translation` nos 189 arquivos |
| 2 | `refactor: replace url with path and re_path` | `django_urls` nos 28 arquivos, com a rota `templates/translations` de volta a `re_path` (R3.1) |
| 3 | `refactor: replace removed encoding and http utils` | `utils_encoding` e `utils_http`, com as três f-strings (R3.2) e os dois `allowed_hosts=` (R3.3) |
| 4 | `refactor: replace is_ajax and timezone.utc` | à mão, com o import sem uso (R3.5) |
| 5 | `test: fail if removed django 4.0 apis remain` | `RemovedDjango40ApiInventoryTest` (AC-3) |
| 6 | `test: fail on django 4.0 removal warnings` | filtro da FR-004 |
| 7 | `docs: add django upgrade entry to changelog` | bullet `* chore:` sob `3.115.6`, acima do `3.115.5` do topo de `main` |
| 8 | `docs: close spec 025 and plan spec 026` | FR-007 e os documentos desta spec |

O isort e o Black rodam ao fim de cada commit, e cada commit fica com o `./code_check.py` limpo.

## Decisão: um PR

Com a faixa inicial de 1.757 a 1.927 linhas, o plano propôs duas opções em 2026-12-11: manter um PR só, ou separar o `ugettext` numa spec filha nova, com o resto e o filtro ficando na 026. O dono da spec escolheu manter um PR só, como dizem as D-3 e FR-008. A estimativa vigente é 1.974.

- A tabela "Etapas e specs filhas" da 024 não ganha linha nova. 026, 027 e 028 não mudam.
- `tasks.md` fica enxuto, porque é a parte da estimativa com maior variação.
- O tamanho é medido de novo antes do merge, com o comando do [quickstart.md](quickstart.md). Se a soma chegar a 2.000, T019 grava a exceção da D-3 no Principle I, com bump MINOR (`3.2.0` → `3.3.0`) no Sync Impact Report.

## Achado fora do escopo: `{% ifequal %}`

O Django 4.0 remove `{% ifequal %}`, e a tag aparece em oito linhas de `templates/contacts/contactgroup_read.haml` e `templates/channels/channel_read.haml` ([research.md](research.md) R8). Ela não está na FR-006 da 024 nem na FR-001 desta spec, e o filtro não a pega, porque o aviso é atribuído ao Django. Este plano não amplia o escopo (XVI). O dono da 024 decide onde tratar a tag antes da etapa 1, quando o `HamlTemplatesCompileTest` vai falhar nesses dois templates.

## Rastreabilidade com a 024

| 024 | Exige | Onde neste plano |
|---|---|---|
| FR-001 | uma spec por PR; CI verde | "Decisão: um PR" |
| FR-002 | nenhuma rota muda de casamento nem de kwarg | R3.1; commit 2 |
| FR-006 | trocas das APIs removidas | "Commits", 1 a 4 |
| FR-019 | filtro em `if TESTING:` de `settings_common.py` | "Filtro da FR-004 (D-2)" |
| FR-020 | smoke em staging antes de produção | Rollout da spec |
| FR-025 | rollback descrito no PR | Rollout da spec |

## Project Structure

### Documentation (this feature)

```text
specs/026-django-upgrade-stage0-removed-apis/
├── spec.md
├── plan.md                         # este arquivo
├── research.md                     # Phase 0 (R1 a R8)
├── data-model.md                   # Phase 1 (sem migration)
├── quickstart.md                   # Phase 1 (ambiente, gates e guardas)
├── checklists/requirements.md
└── tasks.md                        # Phase 2 (/speckit-tasks)
```

Sem `contracts/`: nenhuma rota muda de contrato.

### Source Code (repository root)

```text
temba/**                            # 214 arquivos do inventário em 1e51a6cfa (research.md R6)
temba/tests/tests_removed_in_django40.py  # AC-3, fora do inventário
temba/settings_common.py            # trocas da linha 13 e filtro da FR-004
WENI-CHANGELOG.md                   # bullet chore sob 3.115.6
specs/024-django-5-2-upgrade/spec.md   # FR-007: linha da 025
specs/025-django-upgrade-stage0/spec.md  # FR-007: Status Implemented
.specify/feature.json               # ponteiro do speckit
.cursor/rules/specify-rules.mdc     # ponteiro do agente
```

**Structure Decision**: nenhuma estrutura nova; as trocas acontecem onde as APIs são usadas.

## Complexity Tracking

Sem violações da constitution a justificar.
