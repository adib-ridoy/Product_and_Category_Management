import pytest

from app.api.dependencies import get_db


class FakeSession:
    closed = False

    def close(self) -> None:
        self.closed = True


def test_get_db_closes_session_after_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession()
    monkeypatch.setattr("app.api.dependencies.SessionLocal", lambda: session)

    dependency = get_db()
    assert next(dependency) is session

    with pytest.raises(StopIteration):
        next(dependency)

    assert session.closed


def test_get_db_closes_session_when_request_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession()
    monkeypatch.setattr("app.api.dependencies.SessionLocal", lambda: session)

    dependency = get_db()
    next(dependency)

    with pytest.raises(RuntimeError, match="request failed"):
        dependency.throw(RuntimeError("request failed"))

    assert session.closed
