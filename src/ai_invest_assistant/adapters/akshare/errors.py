"""Adapter-level errors for market data providers."""


class MarketDataError(RuntimeError):
    """Base error for market data adapter failures."""


class MarketDataUnavailableError(MarketDataError):
    """Raised when upstream market data cannot be obtained."""


class MarketDataMappingError(MarketDataError):
    """Raised when upstream data cannot be mapped to domain objects."""
