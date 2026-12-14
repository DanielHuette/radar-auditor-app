import re
from urllib.parse import urlsplit

from pydantic import HttpUrl, TypeAdapter, ValidationError

CITY = (
    r"(?:Bad\s)?[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)*"
    r"(?:\s(?:am|an der|in der|im|ob der|bei)\s[A-ZÄÖÜ][a-zäöüß]+)?"
    r"(?:\s\([A-ZÄÖÜ][a-zäöüß]+\))?"
)
POSTAL_CITY_PATTERN = re.compile(rf"(?<![\d.])(\d{{5}})\s+({CITY})")
STREET_PATTERN = re.compile(
    r"([A-ZÄÖÜ][A-Za-zÄÖÜäöüß.\- ]*?[A-Za-zäöüß.]\s?\d{1,4}\s?[a-zA-Z]?"
    r"(?:\s?[-–/]\s?\d{1,4}\s?[a-zA-Z]?)?)\s*$"
)
PHONE_PATTERN = re.compile(
    r"(?<![\d+])(?:(?:\+|00)49[\s\-/]*(?:\(0\)[\s\-/]*)?|\(?0)[1-9][\d\s\-/()]{4,20}\d"
)
PHONE_LABEL_PATTERN = re.compile(r"\b(?:tel|telefon|fon|phone|mobil)\b", re.IGNORECASE)
FAX_LABEL_PATTERN = re.compile(r"\bfax\b", re.IGNORECASE)
URL_PATTERN = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
HOST_PATTERN = re.compile(r"[^\s.]+(\.[^\s.]+)+")
MIN_PHONE_DIGITS = 7
MAX_PHONE_DIGITS = 15

LEGAL_FORM_PATTERN = re.compile(
    r"(?<![\w])(?:gmbh\s*&\s*co\.?\s*kg|ggmbh|gmbh|mbh|e\.\s?k(?:fm)?\.?|"
    r"ug\s*\(haftungsbeschränkt\)|ug|ohg|kg|gbr|ag|inh\.)(?![\w])",
)
STREET_SUFFIX_PATTERN = re.compile(r"(straße|strasse|str\.)(?=\s|\d|$)")
PUNCTUATION_PATTERN = re.compile(r"[,;|·•]")

_HTTP_URL_ADAPTER: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)


def collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


def normalise_name(name: str) -> str:
    lowered = re.sub(r"[*_`#\"„“”]", "", name.lower())
    without_forms = LEGAL_FORM_PATTERN.sub(" ", lowered)
    return collapse_whitespace(without_forms).strip(" ,.-&")


def normalise_address(address: str) -> str:
    lowered = STREET_SUFFIX_PATTERN.sub("str ", address.lower())
    without_separators = PUNCTUATION_PATTERN.sub(" ", lowered)
    return collapse_whitespace(without_separators)


def normalise_phone(phone: str) -> str:
    stripped = phone.strip().replace("(0)", "")
    digits = re.sub(r"\D", "", stripped)
    if stripped.startswith("+49"):
        return "0" + digits[2:]
    if digits.startswith("0049"):
        return "0" + digits[4:]
    return digits


def find_phone(text: str) -> str | None:
    labelled: list[str] = []
    unlabelled: list[str] = []
    for line in text.splitlines():
        if FAX_LABEL_PATTERN.search(line) and not PHONE_LABEL_PATTERN.search(line):
            continue
        for match in PHONE_PATTERN.finditer(line):
            candidate = match.group(0).strip()
            if MIN_PHONE_DIGITS <= len(re.sub(r"\D", "", candidate)) <= MAX_PHONE_DIGITS:
                target = labelled if PHONE_LABEL_PATTERN.search(line) else unlabelled
                target.append(candidate)
    candidates = labelled or unlabelled
    return candidates[0] if candidates else None


def find_address(lines: list[str]) -> dict[str, str]:
    for index, line in enumerate(lines):
        match = POSTAL_CITY_PATTERN.search(line)
        if match is None:
            continue
        address = {"postal_code": match.group(1), "city": match.group(2)}
        street = _street_before(line[: match.start()]) or (
            _street_before(lines[index - 1]) if index > 0 else None
        )
        if street:
            address["street"] = street
        return address
    return {}


def _street_before(text: str) -> str | None:
    segment = re.split(r"[,|·•–]", text.strip(" ,|·•–"))[-1].strip()
    match = STREET_PATTERN.search(segment)
    return collapse_whitespace(match.group(1)) if match else None


def find_urls(text: str) -> list[str]:
    found: list[str] = []
    for match in URL_PATTERN.finditer(text):
        url = match.group(0).rstrip(".,;:!?*")
        if url not in found:
            found.append(url)
    return found


def parse_http_url(value: str) -> HttpUrl | None:
    try:
        return _HTTP_URL_ADAPTER.validate_python(value)
    except ValidationError:
        return None


def host_of(url: str | HttpUrl | None) -> str | None:
    if url is None:
        return None
    text = str(url).strip()
    if text and "://" not in text and not text.startswith("//"):
        text = f"//{text}"
    host = urlsplit(text).hostname
    if not host or not HOST_PATTERN.fullmatch(host):
        return None
    return host.removeprefix("www.")


def site_key(host: str) -> str:
    return host.lower().removeprefix("www.")
