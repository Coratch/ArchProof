class ArchProofError(Exception):
    """Base class for expected ArchProof failures."""


class InvalidTransitionError(ArchProofError):
    """Raised when a decision lifecycle transition is not allowed."""


class BudgetExceededError(ArchProofError):
    """Raised when an analysis crosses a configured budget."""


class AnalysisTimeoutError(ArchProofError):
    """Raised when an analysis crosses its wall-clock deadline."""


class ProviderError(ArchProofError):
    """Raised when a model provider cannot produce a trustworthy result."""


class GitHubError(ArchProofError):
    """Raised when GitHub rejects an authenticated request."""
