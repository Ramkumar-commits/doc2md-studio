"""Converter registry mapping supported file extensions to hardened converters."""

from __future__ import annotations

from pathlib import Path

from doc2md_studio.converters.base import BaseConverter
from doc2md_studio.converters.docx_converter import DocxConverter
from doc2md_studio.converters.html_converter import HtmlConverter
from doc2md_studio.converters.pdf_converter import PdfConverter
from doc2md_studio.converters.pptx_converter import PptxConverter
from doc2md_studio.converters.tabular_converter import TabularConverter
from doc2md_studio.converters.text_converter import (
    JsonConverter,
    PlainTextConverter,
    XmlConverter,
)
from doc2md_studio.converters.xlsx_converter import XlsxConverter
from doc2md_studio.exceptions import UnsupportedFormatError


class ConverterRegistry:
    """Thread-safe registry of offline document-to-Markdown converters."""

    def __init__(self) -> None:
        self._converters: dict[str, BaseConverter] = {}
        for converter in (
            PdfConverter(),
            DocxConverter(),
            XlsxConverter(),
            PptxConverter(),
            HtmlConverter(),
            TabularConverter(),
            XmlConverter(),
            JsonConverter(),
            PlainTextConverter(),
        ):
            self.register(converter)

    def register(self, converter: BaseConverter) -> None:
        """Register a converter for all of its declared file extensions."""
        for ext in converter.supported_extensions:
            self._converters[ext.lower()] = converter

    def get(self, path: Path) -> BaseConverter:
        """Look up the converter matching path's lowercase extension."""
        ext = path.suffix.lower()
        converter = self._converters.get(ext)
        if converter is None:
            raise UnsupportedFormatError(f"No converter registered for extension '{ext}'.")
        return converter


__all__ = ["BaseConverter", "ConverterRegistry"]
