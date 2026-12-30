---
paths:
  - "app/modules/**/model.py"
  - "app/modules/**/enums.py"
  - "alembic/**"
---

# Models e migrations

Tabelas, campos e relações vêm de `docs/database.md`. Model e migration entram no mesmo commit. Mudança aprovada na modelagem atualiza ali o diagrama, as Regras e o `database.png`, também nesse commit.

## Colunas

```python
company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))  # nullable pelo tipo
name: Mapped[str] = mapped_column(String(200))
price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # nunca float; no JSON sai como texto
custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
updated_at: Mapped[datetime] = mapped_column(  # com __mapper_args__ = {"eager_defaults": True}
    DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
)  # assim o PATCH devolve a data nova sem db.refresh
type: Mapped[TaskType] = mapped_column(  # class TaskType(StrEnum), em enums.py
    Enum(
        TaskType,
        name="task_type",
        native_enum=False,
        create_constraint=True,
        values_callable=lambda e: [m.value for m in e],  # sem isto grava "CALL", não "call"
    )
)
```

- Tamanhos: nome de pessoa, contato ou lead 200; nome de configuração (tag, etapa, funil, motivo) 100; e-mail 320; telefone 30; cor 7 (`#rrggbb`); texto longo `Text`.
- `JSONB` direto, sem `with_variant`: o SQLite dos testes aceita.
- Unique de negócio inclui a empresa: `UniqueConstraint("company_id", "email", name="uq_contacts_company_id_email")`. Nome único não diferencia maiúscula: `Index("uq_tags_company_id_name_lower", "company_id", text("lower(name)"), unique=True)`.
- Tabela que cresce com o uso (`leads`, `tasks`, `history`) tem índice que começa por `company_id`; unique com a empresa já serve. Sem ele, listar 20 registros de uma empresa pequena varre os de todas: 12 ms contra 0,04 ms, em 300 mil linhas.
- Índice de FK usada como filtro leva `company_id` logo depois dela: `(lead_id, company_id, due_at, id)`. Sem ele, a consulta repetida lê o índice da empresa inteira: 0,6 ms viram 5 ms. `tests/test_main.py` confere.
- Índice parcial para duas colunas nulas usa `coalesce(a, b) IS NULL`, igual na consulta. Com dois `IS NULL`, o planejador varre a chave primária: 185 ms contra 0,03 ms.
- Índice com função que só o Postgres tem leva `.ddl_if(dialect="postgresql")` no model, para o SQLite dos testes pular: veja `ix_contacts_search`. `alembic check` acusa se a expressão do model e a do banco ficarem diferentes.
- Chave `BigInteger` leva `.with_variant(Integer, "sqlite")` no model: o SQLite só numera sozinho a que é `Integer`.
- Lead ou contato, exatamente um (`tasks`, `taggings`): `CheckConstraint("(lead_id IS NULL) <> (contact_id IS NULL)", name="ck_tasks_target")`. Sem `num_nonnulls`: o SQLite dos testes não tem. Em `history`, os dois nulos valem no evento da empresa: veja `ck_history_target`.

## Migration

1. `docker compose up -d db` e `uv run alembic upgrade head`.
2. `uv run alembic revision --autogenerate -m "tags"`. Sem Docker, escreva à mão no formato da última e avise no resumo que não foi aplicada.
3. Corrija o arquivo gerado:
   - Tipo igual ao do model: `postgresql.JSONB()` e não `sa.JSON()`, `sa.DateTime(timezone=True)`. `alembic check` acusa a diferença.
   - Constraint com nome `None` ganha nome (`fk_tags_company_id`, `uq_...`, `ck_...`); sem nome, o downgrade quebra.
   - FK do pai antes da do filho (`pipeline_id`, depois `stage_id`): o Postgres confere na ordem de criação, e ao contrário criar o registro enquanto alguém exclui o pai dá deadlock.
   - Coluna obrigatória em tabela que já existe precisa de `server_default`, ou de três passos: nullable, preencher, `NOT NULL`. Só dispensa se nenhuma rota gravou na tabela.
4. Com banco: `upgrade head`, `downgrade -1`, `upgrade head`. Sem banco: `uv run alembic upgrade head --sql`. `alembic check` não compara CHECK nem o `WHERE` de índice parcial: confira com `\d tabela`. Downgrade que volta para `NOT NULL` preenche os nulos antes.
5. `uv run alembic heads` mostra uma só. Apareceram duas: aponte o `down_revision` da sua para a outra.

Migration que já está na `main` não se edita: crie outra.
