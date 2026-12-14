from pathlib import Path

SCRIPT_DIR = Path(__file__).parent / "js"
LABEL_PLACEHOLDER = "__DESCRIBE__"
INTERACTIVE_SELECTOR = (
    "a[href], button, input:not([type=hidden]), select, textarea, summary, iframe, "
    "[role=button], [role=link], [role=checkbox], [role=tab], [role=menuitem], [role=switch], "
    "[onclick], [tabindex]:not([tabindex='-1'])"
)
SPACING_CSS = (
    "* { line-height: 1.5 !important; letter-spacing: 0.12em !important; "
    "word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }"
)


def _read(name: str) -> str:
    return (SCRIPT_DIR / f"{name}.js").read_text(encoding="utf-8")


DESCRIBE = _read("describe").strip()


def _labelled(name: str) -> str:
    return _read(name).replace(LABEL_PLACEHOLDER, DESCRIBE)


PAGE_FACTS = _read("page_facts")
AXE_RUN = _read("axe_run")
TARGETS = _labelled("targets")
CLIPPED_TEXT = _labelled("clipped_text")
REFLOW = _labelled("reflow")
MARK_INTERACTIVE = _labelled("mark_interactive")
FOCUS_NOW = _labelled("focus_now")
ELEMENT_STYLE = _read("element_style")
MEDIA = _read("media")
FORMS = _read("forms")
IMAGES = _read("images")
LINKS = _read("links")
REJECT_CONSENT = _read("reject_consent")
STRUCTURE = _labelled("structure")
TOP_PX = 250
MENU_PATTERN = r"men[uü]|navigation|☰"
ABOUT_PATTERN = r"über uns|ueber-uns|about|team|wir sind|unternehmen|geschichte|philosophie"
CONSENT_PATTERN = r"cookie|einwillig|zustimm|consent"
LAW_PATTERN = r"§\s*5\s*TMG|Telemediengesetz|TTDSG|Telekommunikation-Telemedien-Datenschutz-Gesetz"
CURRENT_LAW_PATTERN = r"TDDDG|\bDDG\b|Digitale-Dienste-Gesetz"
TEXT_CHARS = 4000
