class DomainError(Exception):
    """Business rule violation, translated to an HTTP response in app.main."""

    status_code = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class RuleViolationError(DomainError):
    status_code = 422
