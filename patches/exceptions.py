# patches/exceptions.py

"""Custom exceptions for patch management operations."""


class PatchError(Exception):
    """Base exception for all patch management errors."""


class InvalidPatchError(PatchError):
    """Raised when patch content is malformed or invalid."""


class UnsafePatchPathError(PatchError):
    """Raised when a patch references an unsafe repository path."""


class PatchApplicationError(PatchError):
    """Raised when Git cannot apply a patch successfully."""


class PatchValidationError(PatchError):
    """Raised when a patch fails pre-application validation."""


class PatchRollbackError(PatchError):
    """Raised when reverting a failed patch application fails."""


# patches/exceptions.py


class PatchStagingError(PatchError):
    """Raised when a temporary patch staging workspace cannot be prepared."""


class PatchPromotionError(PatchError):
    """Raised when verified staging changes cannot be promoted safely."""
