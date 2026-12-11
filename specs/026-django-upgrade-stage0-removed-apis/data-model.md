# Data Model: etapa 0 do upgrade do Django, parte 2

**Feature**: `026-django-upgrade-stage0-removed-apis` | **Plan**: [plan.md](plan.md)

Nenhuma entidade, campo, índice ou migration muda. `./code_check.py` e `makemigrations --check --dry-run` não podem gerar migration (AC-5).

- **Schema**: inalterado. Nenhum dos 214 arquivos do inventário é migration ([research.md](research.md) R6). As migrations que usam `contrib.postgres.fields.jsonb.JSONField` (`contacts/0128_squashed.py` e `tickets/0004_squashed.py`) ficam como estão, porque são históricas e não emitem aviso Python (R8).
- **Strings traduzíveis**: `gettext*` e `ngettext*` são aliases de `ugettext*` e `ungettext*`, então nenhum `msgid` muda e `locale/` fica igual (FR-003).
- **Dados em UTC**: `datetime.timezone.utc` e o `django.utils.timezone.utc` do 3.2 (`pytz.utc`) representam o mesmo instante, e `isoformat()` devolve `+00:00` nos dois. As datas lidas e gravadas por `api/v2/views.py` e `api/v2/internals/contacts/views.py` não mudam.
- **Kwargs de rota**: nenhum tipo muda. `template_id` continua `str` casado por `\d+` (FR-005, R3.1).
