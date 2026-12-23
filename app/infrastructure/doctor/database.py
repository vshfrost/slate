"""Ревізія бази за Alembic й ліміт скачувань з налаштувань: лише читання."""

from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from application.ports.doctor import ProbeFailed
from infrastructure.db.migrate import heads

_CONNECT_TIMEOUT = 5
_LIMIT = text("SELECT value FROM settings WHERE key = 'download_limit_gb'")


class AlembicDatabase:
    def installed_heads(self) -> tuple[str, ...]:
        return heads()

    def current_revisions(self, url: str) -> tuple[str, ...]:
        """Текст помилки без адреси: у ній пароль бази."""
        try:
            engine = create_engine(
                url, connect_args={"connect_timeout": _CONNECT_TIMEOUT}
            )
            try:
                with engine.connect() as connection:
                    current = MigrationContext.configure(connection).get_current_heads()
            finally:
                engine.dispose()
        except SQLAlchemyError as error:
            raise ProbeFailed(f"помилка з'єднання ({type(error).__name__})") from None
        return tuple(sorted(current))

    def download_limit_gb(self, url: str) -> int | None:
        try:
            engine = create_engine(
                url, connect_args={"connect_timeout": _CONNECT_TIMEOUT}
            )
            try:
                with engine.connect() as connection:
                    found = connection.execute(_LIMIT).scalar_one_or_none()
            finally:
                engine.dispose()
        except SQLAlchemyError as error:
            raise ProbeFailed(f"помилка з'єднання ({type(error).__name__})") from None
        return found if isinstance(found, int) and not isinstance(found, bool) else None
