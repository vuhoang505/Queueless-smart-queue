from __future__ import annotations

import os

test_database_url = os.getenv("QUEUELESS_TEST_DATABASE_URL")
if test_database_url and test_database_url.rsplit("/", 1)[-1].endswith("_test"):
    os.environ["QUEUELESS_DATABASE_URL"] = test_database_url
else:
    os.environ.setdefault(
        "QUEUELESS_DATABASE_URL", "postgresql+asyncpg://queueless:queueless@localhost/queueless_test"
    )
os.environ.setdefault("QUEUELESS_JWT_SECRET", "test-jwt-secret-that-is-at-least-thirty-two-characters")
os.environ.setdefault(
    "QUEUELESS_TICKET_TOKEN_SECRET", "test-ticket-secret-that-is-at-least-thirty-two-characters"
)
os.environ.setdefault("QUEUELESS_ENVIRONMENT", "test")

