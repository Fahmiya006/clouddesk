"""Health-check logic, kept separate from HTTP so it can be reused and tested."""

import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def is_database_reachable(db: Session) -> bool:
    """Run the simplest possible query. True if PostgreSQL answers."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        logger.exception("Database health check failed")
        return False
