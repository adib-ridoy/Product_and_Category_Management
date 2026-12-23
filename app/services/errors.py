from sqlalchemy.exc import IntegrityError


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def is_postgres_constraint(
    error: IntegrityError,
    sqlstate: str,
    constraint_name: str,
) -> bool:
    original = error.orig
    diagnostics = getattr(original, "diag", None)
    return (
        getattr(original, "sqlstate", None) == sqlstate
        and getattr(diagnostics, "constraint_name", None) == constraint_name
    )
