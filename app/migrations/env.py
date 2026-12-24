"""Alembic env — synchronous, PostGIS-aware.

We use the sync psycopg driver here (not async) because Alembic's autogenerate
runs pure SQL introspection; async gives no benefit and adds complexity.

GeoAlchemy2 auto-registers spatial types on import so autogenerate handles
Geometry / Geography columns without extra plumbing.
"""

from logging.config import fileConfig

import geoalchemy2  # noqa: F401 — registers spatial types with SQLAlchemy
from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.core import rate_limit as _rate_limit  # noqa: F401
from app.core.db import Base

# Import every domain's models so their tables show up in Base.metadata
from app.domains.activities import models as _activities  # noqa: F401
from app.domains.expenses import models as _expenses  # noqa: F401
from app.domains.farms import models as _farms  # noqa: F401
from app.domains.media import models as _media  # noqa: F401
from app.domains.notifications import models as _notifications  # noqa: F401
from app.domains.plots import models as _plots  # noqa: F401
from app.domains.satellite import models as _satellite  # noqa: F401
from app.domains.tasks import models as _tasks  # noqa: F401
from app.domains.users import models as _users  # noqa: F401
from app.domains.verification import models as _verification  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ConfigParser treats "%" as special, and URL-encoded passwords contain it.
config.set_main_option("sqlalchemy.url", settings.database_url_sync.replace("%", "%%"))
target_metadata = Base.metadata


def _include_object(obj, name, type_, reflected, compare_to):
    # Skip PostGIS's own tables — they're managed by the extension.
    if type_ == "table" and name in {"spatial_ref_sys"}:
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url_sync,
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=_include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=_include_object,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
