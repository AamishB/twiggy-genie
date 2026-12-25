class TwiggyError(Exception):
    """A business-rule failure with a stable code, so agents can react to it."""

    status = 400

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class NotFound(TwiggyError):
    status = 404


class Conflict(TwiggyError):
    status = 409


class Blocked(TwiggyError):
    """A safety or business rule refused the action."""

    status = 422