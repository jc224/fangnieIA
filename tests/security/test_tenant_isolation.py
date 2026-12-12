from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from app.config import get_settings
from app.db import get_engine, platform_session, tenant_session
from app.models import (
    AgentRun,
    ApprovalRequest,
    Base,
    Contact,
    Event,
    FollowUp,
    Invoice,
    Lead,
    LlmCall,
    MediaAsset,
    Payment,
    PostMetric,
    Product,
    Quote,
    QuoteLine,
    SocialAccount,
    SocialInteraction,
    SocialPost,
    Task,
    ToolCall,
    UsageCost,
)

GLOBAL_TABLES = ["alembic_version", "tenant", "app_user", "membership", "login_code"]
GLOBAL_TABLES += ["webhook_event"]

UNPROTECTED_TABLES = text("""
    SELECT c.relname FROM pg_class c
    WHERE c.relnamespace = 'public'::regnamespace
      AND c.relkind IN ('r', 'p')
      AND c.relname <> ALL(:global_tables)
      AND NOT (
        c.relrowsecurity AND c.relforcerowsecurity
        AND EXISTS (SELECT FROM pg_policies p WHERE p.tablename = c.relname)
        AND NOT EXISTS (
          SELECT FROM pg_policies p
          WHERE p.tablename = c.relname
            AND (coalesce(p.qual, '') NOT LIKE '%app.tenant_id%'
              OR coalesce(p.with_check, '') NOT LIKE '%app.tenant_id%')
        )
      )
""")


def unprotected_tables(connection: Connection) -> set[str]:
    return set(connection.scalars(UNPROTECTED_TABLES, {"global_tables": GLOBAL_TABLES}))


def build_rows(tenant_id: UUID) -> list[Base]:
    run = AgentRun(id=uuid4(), tenant_id=tenant_id, agent="sales", trigger="test", status="done")
    account = SocialAccount(
        id=uuid4(),
        tenant_id=tenant_id,
        platform="facebook",
        external_id=str(tenant_id),
        name="Page",
        access_token_enc=b"token",
    )
    contact = Contact(id=uuid4(), tenant_id=tenant_id, source="facebook", external_id="author")
    post = SocialPost(
        id=uuid4(),
        tenant_id=tenant_id,
        platform="facebook",
        theme="Astuce",
        format="text",
        text="Texte",
        text_soussou="Texte",
        hashtags=["#test"],
        call_to_action="",
        media_idea="",
        scheduled_at=datetime(2026, 12, 9, tzinfo=UTC),
    )
    lead = Lead(id=uuid4(), tenant_id=tenant_id, contact_id=contact.id)
    message = SocialInteraction(
        id=uuid4(),
        tenant_id=tenant_id,
        account_id=account.id,
        kind="comment",
        external_id="comment",
        author_external_id="author",
        text="Texte",
        received_at=datetime(2026, 12, 9, tzinfo=UTC),
    )
    quote = Quote(
        id=uuid4(),
        tenant_id=tenant_id,
        lead_id=lead.id,
        number="D-2026-0001",
        customer_name="Client",
        total_gnf=1,
        deposit_gnf=0,
        valid_until=date(2026, 12, 24),
        pdf_path="devis",
    )
    invoice = Invoice(
        id=uuid4(),
        tenant_id=tenant_id,
        number="F-2026-12",
        period_start=date(2026, 12, 1),
        amount_gnf=1,
    )
    return [
        run,
        ApprovalRequest(
            tenant_id=tenant_id,
            agent="sales",
            action_type="send_quote",
            target_label="Client",
            draft="Brouillon",
        ),
        Event(tenant_id=tenant_id, type="lead.created", entity_type="lead"),
        ToolCall(tenant_id=tenant_id, agent_run_id=run.id, name="obtenir_prix", risk="read"),
        LlmCall(tenant_id=tenant_id, agent_run_id=run.id, purpose="test", model="test"),
        UsageCost(tenant_id=tenant_id, day=date(2026, 12, 9), agent="sales", model="test"),
        account,
        message,
        MediaAsset(tenant_id=tenant_id, storage_path="photo", mime="image/png", size_bytes=1),
        post,
        contact,
        lead,
        Product(tenant_id=tenant_id, name="Site", unit="forfait", unit_price_gnf=1),
        quote,
        QuoteLine(
            tenant_id=tenant_id,
            quote_id=quote.id,
            position=0,
            label="Site",
            unit="forfait",
            quantity=1,
            unit_price_gnf=1,
            line_total_gnf=1,
            price_is_minimum=False,
        ),
        invoice,
        Payment(
            tenant_id=tenant_id,
            quote_id=quote.id,
            amount_gnf=1,
            expires_at=datetime(2026, 12, 20, tzinfo=UTC),
        ),
        FollowUp(
            tenant_id=tenant_id,
            lead_id=lead.id,
            interaction_id=message.id,
            step="d1",
            due_at=datetime(2026, 12, 10, tzinfo=UTC),
        ),
        Task(tenant_id=tenant_id, title="Appeler", created_by="user"),
        PostMetric(
            tenant_id=tenant_id,
            post_id=post.id,
            captured_on=date(2026, 12, 9),
            reactions=0,
            comments=0,
            shares=0,
        ),
    ]


TABLES = [row.__tablename__ for row in build_rows(uuid4())]


@pytest.fixture
async def seeded(tenants: tuple[UUID, UUID]) -> tuple[UUID, UUID]:
    for tenant_id in tenants:
        async with tenant_session(tenant_id) as session:
            # One at a time: without relationships, nothing orders parents first.
            for row in build_rows(tenant_id):
                session.add(row)
                await session.flush()
    return tenants


async def count_rows(tenant_id: UUID, table: str, owner_id: UUID) -> int:
    async with tenant_session(tenant_id) as session:
        query = text(f"SELECT count(*) FROM {table} WHERE tenant_id = :owner_id")
        return await session.scalar(query, {"owner_id": owner_id}) or 0


@pytest.mark.usefixtures("migrated_database")
def test_every_business_table_is_protected_and_covered() -> None:
    with create_engine(get_settings().database_owner_url).connect() as connection:
        assert unprotected_tables(connection) == set()
        rls_tables = connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND rowsecurity")
        )
        assert set(rls_tables) == set(TABLES)


@pytest.mark.usefixtures("migrated_database")
def test_table_without_policy_is_detected() -> None:
    with create_engine(get_settings().database_owner_url).connect() as connection:
        connection.execute(text("CREATE TABLE probe (tenant_id uuid)"))
        assert unprotected_tables(connection) == {"probe"}
        connection.rollback()


@pytest.mark.parametrize("table", TABLES)
async def test_other_tenant_cannot_read(seeded: tuple[UUID, UUID], table: str) -> None:
    tenant_a, tenant_b = seeded
    assert await count_rows(tenant_a, table, tenant_a) == 1
    assert await count_rows(tenant_b, table, tenant_a) == 0


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE {} SET tenant_id = tenant_id WHERE tenant_id = :id RETURNING 1",
        "DELETE FROM {} WHERE tenant_id = :id RETURNING 1",
    ],
    ids=["update", "delete"],
)
async def test_other_tenant_cannot_modify(
    seeded: tuple[UUID, UUID], table: str, statement: str
) -> None:
    tenant_a, tenant_b = seeded
    query = text(statement.format(table))
    if table == "event":
        with pytest.raises(DBAPIError, match="permission denied"):
            async with tenant_session(tenant_b) as session:
                await session.execute(query, {"id": tenant_a})
    else:
        async with tenant_session(tenant_b) as session:
            assert (await session.execute(query, {"id": tenant_a})).all() == []
    assert await count_rows(tenant_a, table, tenant_a) == 1


@pytest.mark.parametrize("position", range(len(TABLES)), ids=TABLES)
async def test_other_tenant_cannot_insert(tenants: tuple[UUID, UUID], position: int) -> None:
    tenant_a, tenant_b = tenants
    with pytest.raises(DBAPIError, match="row-level security"):
        async with tenant_session(tenant_b) as session:
            session.add(build_rows(tenant_a)[position])


async def test_no_row_visible_without_tenant(seeded: tuple[UUID, UUID]) -> None:
    async with tenant_session(seeded[0]) as session:
        connection_id = await session.scalar(text("SELECT pg_backend_pid()"))
    async with get_engine(get_settings().database_url).connect() as connection:
        assert await connection.scalar(text("SELECT pg_backend_pid()")) == connection_id
        for table in TABLES:
            assert await connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0


async def test_application_role_cannot_bypass_rls(tenants: tuple[UUID, UUID]) -> None:
    async with tenant_session(tenants[0]) as session:
        role = await session.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        )
        assert role.one() == (False, False)
        owned = text("SELECT count(*) FROM pg_tables WHERE tableowner = current_user")
        assert await session.scalar(owned) == 0


async def test_application_role_cannot_read_webhook_events(tenants: tuple[UUID, UUID]) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant_session(tenants[0]) as session:
            await session.execute(text("SELECT * FROM webhook_event"))


async def test_platform_session_reads_all_tenants(seeded: tuple[UUID, UUID]) -> None:
    async with platform_session() as session:
        tenant_ids = set(await session.scalars(text("SELECT tenant_id FROM usage_cost")))
    assert set(seeded) <= tenant_ids
