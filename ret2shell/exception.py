class PlatformError(Exception):
    def __init__(self, message, status=None, retry_after=0, reason=""):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
        self.reason = reason

    @property
    def not_started(self) -> bool:
        """ret2shell answers "game has not started" before start_at."""
        return self.reason.strip().lower() == "game has not started"
