"""Registry for available document parsing services."""

from collections.abc import Callable

from src.models import ExtractionOptions
from src.services.base import ParserService
from src.services.docling import DoclingParserService
from src.services.landing_ai import LandingAIService
from src.services.marker import MarkerParserService
from src.services.mistral_ocr import MistralOCRService
from src.services.qwen25_vl import Qwen25VLService
from src.services.reducto import ReductoService
from src.services.unlimited_ocr_mlx import UnlimitedOCRMLXService

ParserFactory = Callable[[ExtractionOptions], ParserService]

_PARSER_FACTORIES: dict[str, ParserFactory] = {
    "marker": MarkerParserService,
    "mistral_ocr": MistralOCRService,
    "unlimited_ocr_mlx": UnlimitedOCRMLXService,
    "docling": DoclingParserService,
    "reducto": ReductoService,
    "landing_ai": LandingAIService,
    "qwen25_vl": Qwen25VLService,
}


def available_parser_libraries() -> tuple[str, ...]:
    """Return parser identifiers accepted by the service layer."""
    return tuple(_PARSER_FACTORIES)


def create_parser_service(options: ExtractionOptions) -> ParserService:
    """Create the parser selected in the request options."""
    try:
        factory = _PARSER_FACTORIES[options.parser_library]
    except KeyError as error:
        supported = ", ".join(available_parser_libraries())
        raise ValueError(f"Unknown parser library '{options.parser_library}'. Supported: {supported}") from error
    return factory(options)
