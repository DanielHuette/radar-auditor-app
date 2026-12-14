from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Viewport = Literal["mobil", "computer"]
PageKind = Literal["seite", "produkt"]
SkipReason = Literal["blog", "produkt_stichprobe", "zeit", "fehler", "fremde_seite", "doppelt"]
VideoKind = Literal["eigenes", "eingebettet"]


class AxeNode(BaseModel):
    target: str
    html: str
    summary: str = ""


class AxeRule(BaseModel):
    rule: str
    impact: str | None = None
    tags: list[str] = Field(default_factory=list)
    help: str = ""
    count: int
    nodes: list[AxeNode] = Field(default_factory=list)


class SmallTarget(BaseModel):
    description: str
    width: float
    height: float


class AutoplayVideo(BaseModel):
    source: str
    muted: bool
    controls: bool


class Structure(BaseModel):
    home_top_left: bool = False
    top_links: int = 0
    menu_button: bool = False
    cover: float = 0.0
    cover_what: str = ""
    about_link: bool = False
    https: bool = False
    insecure: list[str] = Field(default_factory=list)
    autoplay: list[AutoplayVideo] = Field(default_factory=list)
    laws: list[str] = Field(default_factory=list)
    current_law: bool = False


class ViewportScan(BaseModel):
    viewport: Viewport
    violations: list[AxeRule] = Field(default_factory=list)
    targets_total: int = 0
    small_count: int = 0
    small_targets: list[SmallTarget] = Field(default_factory=list)
    structure: Structure | None = None


class FocusStop(BaseModel):
    description: str
    x: int
    y: int
    width: int
    height: int
    visible_change: bool | None = None


class KeyboardWalk(BaseModel):
    steps: int
    stops: list[FocusStop] = Field(default_factory=list)
    unreached: list[str] = Field(default_factory=list)
    trapped_at: str | None = None
    complete: bool = False


class Reflow(BaseModel):
    width: int
    overflow_px: int
    offenders: list[str] = Field(default_factory=list)
    clipped: list[str] = Field(default_factory=list)


class Spacing(BaseModel):
    clipped_before: int
    newly_clipped: list[str] = Field(default_factory=list)


class ImageContrast(BaseModel):
    description: str
    text: str
    ratio: float | None
    required: float
    certain: bool


class Video(BaseModel):
    kind: VideoKind
    source: str
    captions: bool | None


class FormField(BaseModel):
    kind: str
    label: str
    name: str = ""
    placeholder: str = ""
    required: bool = False


class Form(BaseModel):
    fields: list[FormField]
    submit: str = ""


class ImageSample(BaseModel):
    file: str
    alt: str


class LinkSample(BaseModel):
    text: str
    target: str


class DeepScan(BaseModel):
    walk: KeyboardWalk | None = None
    narrow: Reflow | None = None
    zoomed: Reflow | None = None
    spacing: Spacing | None = None
    image_contrast: list[ImageContrast] = Field(default_factory=list)
    videos: list[Video] = Field(default_factory=list)
    forms: list[Form] = Field(default_factory=list)
    images: list[ImageSample] = Field(default_factory=list)
    links: list[LinkSample] = Field(default_factory=list)
    screenshots: dict[str, str] = Field(default_factory=dict)
    text: str = ""
    failures: list[str] = Field(default_factory=list)


class PageQuality(BaseModel):
    url: str
    template: str
    kind: PageKind = "seite"
    title: str = ""
    scans: list[ViewportScan] = Field(default_factory=list)
    legal_notice_linked: bool = False
    privacy_linked: bool = False
    deep: DeepScan | None = None


class SkippedPage(BaseModel):
    url: str
    reason: SkipReason


class CookieSeen(BaseModel):
    name: str
    domain: str
    third_party: bool
    tracker: bool


class CookieCheck(BaseModel):
    before_consent: list[CookieSeen] = Field(default_factory=list)
    banner_found: bool = False
    rejected: bool = False


class QualityRaw(BaseModel):
    start_url: str
    measured_at: datetime
    quick: bool
    pages: list[PageQuality] = Field(default_factory=list)
    skipped: list[SkippedPage] = Field(default_factory=list)
    cookies: CookieCheck | None = None
    legal_notice_url: str | None = None
    privacy_url: str | None = None
    shop_detected: bool = False
    booking_detected: bool = False
    crawl_capped: bool = False
    time_limit_hit: bool = False
    templates: dict[str, int] = Field(default_factory=dict)
    failures: list[str] = Field(default_factory=list)

    def page(self, url: str) -> PageQuality | None:
        return next((page for page in self.pages if page.url == url), None)

    def deep_pages(self) -> list[PageQuality]:
        return [page for page in self.pages if page.deep is not None]


Verdict = Literal["bestanden", "teilweise", "nicht_bestanden", "nicht_anwendbar"]


class Evidence(BaseModel):
    page: str = ""
    spot: str = ""


class Judgement(BaseModel):
    check_id: str
    verdict: Verdict
    uncertain: bool
    reason: str
    evidence: list[Evidence] = Field(default_factory=list)


class Judgements(BaseModel):
    judgements: list[Judgement] = Field(default_factory=list)

    def of(self, check_id: str) -> Judgement | None:
        return next((item for item in self.judgements if item.check_id == check_id), None)


Answer = Literal["ja", "nein", "nicht_pruefbar"]


class ManualAnswer(BaseModel):
    check_id: str
    answer: Answer
    note: str = ""
