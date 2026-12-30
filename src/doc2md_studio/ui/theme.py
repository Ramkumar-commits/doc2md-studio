"""Windows 11 Fluent-inspired dark and light color palettes for Tkinter/ttk."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Color tokens applied consistently across Doc2MD Studio."""

    name: str
    bg: str
    surface: str
    surface_alt: str
    border: str
    fg: str
    fg_muted: str
    accent: str
    accent_hover: str
    accent_fg: str
    success: str
    warning: str
    danger: str
    editor_bg: str
    editor_fg: str
    badge_pro_bg: str
    badge_free_bg: str


DARK_THEME = ThemePalette(
    name="dark",
    bg="#111827",
    surface="#1F2937",
    surface_alt="#273244",
    border="#374151",
    fg="#F9FAFB",
    fg_muted="#9CA3AF",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_fg="#FFFFFF",
    success="#10B981",
    warning="#F59E0B",
    danger="#EF4444",
    editor_bg="#0B1120",
    editor_fg="#E5E7EB",
    badge_pro_bg="#065F46",
    badge_free_bg="#374151",
)

LIGHT_THEME = ThemePalette(
    name="light",
    bg="#F3F4F6",
    surface="#FFFFFF",
    surface_alt="#F9FAFB",
    border="#D1D5DB",
    fg="#111827",
    fg_muted="#4B5563",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_fg="#FFFFFF",
    success="#059669",
    warning="#D97706",
    danger="#DC2626",
    editor_bg="#FFFFFF",
    editor_fg="#111827",
    badge_pro_bg="#059669",
    badge_free_bg="#6B7280",
)
