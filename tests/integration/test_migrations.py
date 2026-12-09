import pytest
from alembic import command
from alembic.config import Config


@pytest.mark.usefixtures("migrated_database")
def test_models_match_migrations(alembic_config: Config) -> None:
    command.check(alembic_config)
