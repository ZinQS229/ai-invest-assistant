"""Adapter-level errors for TdxQuant market data."""


class TdxQuantError(RuntimeError):
    """Base error for TdxQuant adapter failures."""


class TdxQuantUnavailableError(TdxQuantError):
    """Raised when TdxQuant cannot provide requested market data."""


class TdxQuantMappingError(TdxQuantError):
    """Raised when TdxQuant data cannot be mapped to domain objects."""
