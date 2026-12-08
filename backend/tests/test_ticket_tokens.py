import secrets
import uuid

from app.core.security import hash_token, issue_ticket_access_token, verify_ticket_access_token


def test_ticket_capability_is_bound_to_ticket_and_nonce() -> None:
    ticket_id = uuid.uuid4()
    nonce = secrets.token_bytes(32)
    token = issue_ticket_access_token(ticket_id, nonce)
    assert verify_ticket_access_token(token, ticket_id, nonce, hash_token(token))
    assert not verify_ticket_access_token(token, ticket_id, secrets.token_bytes(32), hash_token(token))

