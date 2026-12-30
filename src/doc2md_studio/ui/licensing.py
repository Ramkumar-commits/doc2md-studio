"""Edition licensing manager with Microsoft Store Add-On adapter hook."""

from __future__ import annotations

from dataclasses import dataclass

from doc2md_studio.models import EditionTier

PRO_ADDON_STORE_ID = "doc2md_studio_pro_lifetime"


@dataclass(slots=True)
class LicenseManager:
    """Tracks active Free/Pro entitlement without making any unauthorized network calls.

    When packaged for the Microsoft Store via MSIX, wire
    ``verify_microsoft_store_license()`` to ``winrt.windows.services.store.StoreContext``.
    Locally, the desktop app defaults to PRO so contributors and reviewers can evaluate
    every feature and toggle into FREE preview mode at any time.
    """

    tier: EditionTier = EditionTier.PRO
    store_product_id: str = PRO_ADDON_STORE_ID

    @property
    def is_pro(self) -> bool:
        """Return True when Pro features are unlocked."""
        return self.tier == EditionTier.PRO

    def set_tier(self, tier: EditionTier) -> None:
        """Switch active edition tier (used for Store updates and Free/Pro UX preview)."""
        self.tier = tier

    def verify_microsoft_store_license(self) -> EditionTier:
        """Adapter hook for Microsoft Partner Center Add-On license verification.

        Returns the currently active local tier in open-source/dev builds.
        """
        return self.tier
