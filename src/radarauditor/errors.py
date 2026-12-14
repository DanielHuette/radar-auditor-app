from enum import StrEnum


class RadarError(Exception):
    pass


class ConfigurationError(RadarError):
    pass


class CollectionError(RadarError):
    pass


class TransientCollectionError(CollectionError):
    pass


class SearchBlockedError(TransientCollectionError):
    def __init__(self, message: str, url: str = "") -> None:
        super().__init__(message)
        self.url = url


class LoginWallError(TransientCollectionError):
    pass


class PreflightError(CollectionError):
    pass


class AuditHalted(PreflightError):  # noqa: N818
    pass


class ProfileNotFoundError(CollectionError):
    pass


class IdentificationError(CollectionError):
    pass


class MissingInputError(CollectionError):
    pass


class SourceUnavailableError(CollectionError):
    def __init__(self, source: str, message: str) -> None:
        super().__init__(f"{source}: {message}")
        self.source = source


class SourceDisabledError(SourceUnavailableError):
    pass


class DailyCapReachedError(SourceUnavailableError):
    pass


class MonthlyCostCapReachedError(SourceUnavailableError):
    pass


class AuthorizationError(CollectionError):
    pass


class ScoringError(RadarError):
    pass


class RenderError(RadarError):
    pass


class StorageError(RadarError):
    def __init__(self, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason


class HandoffError(RadarError):
    pass


class ClaudeCodeFailure(StrEnum):
    NOT_INSTALLED = "not_installed"
    NOT_LOGGED_IN = "not_logged_in"
    USAGE_LIMIT = "usage_limit"
    TIMEOUT = "timeout"
    FAILED = "failed"


class ClaudeCodeError(RadarError):
    def __init__(self, message: str, failure: ClaudeCodeFailure = ClaudeCodeFailure.FAILED) -> None:
        super().__init__(message)
        self.failure = failure


class AnalysisUnavailableError(RadarError):
    pass


class IntegrationError(RadarError):
    pass


class OptimizationError(RadarError):
    pass
