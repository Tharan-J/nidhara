"""Localization base contracts, supported language registry, and pack lookup."""

from dataclasses import dataclass
from datetime import datetime
import re

SUPPORTED_LANGUAGES = ("en", "ta", "ml", "hi", "kn", "te")

FONT_FAMILIES: dict[str, str] = {
    "en": '"Noto Sans", sans-serif',
    "ta": '"Noto Sans Tamil", "Noto Sans", sans-serif',
    "ml": '"Noto Sans Malayalam", "Noto Sans", sans-serif',
    "hi": '"Noto Sans Devanagari", "Noto Sans", sans-serif',
    "kn": '"Noto Sans Kannada", "Noto Sans", sans-serif',
    "te": '"Noto Sans Telugu", "Noto Sans", sans-serif',
}


_ACTIVITY_ALIGN_RE = re.compile(
    r"(?:Service|Business|Manufacturing|Retail|Trading|Allied)\s+activity\s+'([^']+)'\s+aligns with",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LanguagePack:
    code: str
    name: str
    font_family: str
    months: tuple[str, ...]
    strings: dict[str, str]
    scheme_replacements: dict[str, str]

    def t(self, key: str, **kwargs: object) -> str:
        tmpl = self.strings[key]
        return tmpl.format(**kwargs) if kwargs else tmpl

    def format_month(self, ym: str) -> str:
        try:
            dt = datetime.strptime(ym, "%Y-%m")
            return f"{self.months[dt.month - 1]} {dt.year}"
        except Exception:
            return ym

    def translate_scheme_conditions(self, items: list[str]) -> str:
        cleaned: list[str] = []
        for raw in items:
            s = str(raw)
            if s.startswith("Rule validation note:"):
                continue
            for src, dst in self.scheme_replacements.items():
                s = s.replace(src, dst)
            if "scheme_activity_aligns" in self.strings:
                s = _ACTIVITY_ALIGN_RE.sub(
                    lambda m: self.t("scheme_activity_aligns", activity=m.group(1).replace("_", " ")),
                    s,
                )
            cleaned.append(s)
        return "; ".join(cleaned) or self.t("scheme_confirm_at_sanction")
