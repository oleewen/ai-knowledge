"""Read-only legacy knowledge previews, excluded from distribution."""

class UpgradeError(ValueError):
    """Legacy upgrade refused."""


from .knowledge import (  # noqa: E402
    accept_library_upgrade,
    apply_library_upgrade,
    library_approval_digest,
    list_library_publish_points,
    preview_library_upgrade,
)
