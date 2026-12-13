"""Configuration, typed contracts, access controls and run orchestration."""


class Problem(Exception):
    """A safe, user-facing failure. Do not put secrets or raw provider exceptions here."""

    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status
