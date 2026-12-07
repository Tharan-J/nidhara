"""Multilingual localization packs for Nidhara Lender Assessment Reports."""

from app.services.lender_report.i18n.base import FONT_FAMILIES, SUPPORTED_LANGUAGES, LanguagePack
from app.services.lender_report.i18n.en import EN_PACK
from app.services.lender_report.i18n.glossary import FINANCIAL_GLOSSARY
from app.services.lender_report.i18n.hi import HI_PACK
from app.services.lender_report.i18n.kn import KN_PACK
from app.services.lender_report.i18n.ml import ML_PACK
from app.services.lender_report.i18n.ta import TA_PACK
from app.services.lender_report.i18n.te import TE_PACK

_PACKS: dict[str, LanguagePack] = {
    "en": EN_PACK,
    "ta": TA_PACK,
    "ml": ML_PACK,
    "hi": HI_PACK,
    "kn": KN_PACK,
    "te": TE_PACK,
}


def get_language_pack(language: str) -> LanguagePack:
    """Return the LanguagePack for a supported language code, raising ValueError otherwise."""
    code = (language or "").strip().lower()
    if code not in _PACKS:
        supported = ", ".join(SUPPORTED_LANGUAGES)
        raise ValueError(f"Unsupported report language '{language}'. Supported languages: {supported}.")
    return _PACKS[code]


__all__ = [
    "FONT_FAMILIES",
    "FINANCIAL_GLOSSARY",
    "LanguagePack",
    "SUPPORTED_LANGUAGES",
    "get_language_pack",
]
