import statistics
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from radarauditor.collectors.patterns import find_address
from radarauditor.collectors.places import ProspectPlace
from radarauditor.prospects.criteria import ContactStatus, ContactWay, ProspectCriteria, SignalId

CLOSED_STATUSES = frozenset({"CLOSED_PERMANENTLY", "CLOSED_TEMPORARILY"})


class ResultContactWay(BaseModel):
    model_config = ConfigDict(frozen=True)

    channel: str
    label: str
    status: ContactStatus
    note: str


class ProspectResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    rank: int
    place_id: str
    name: str
    address: str
    street: str
    postal_code: str
    city: str
    phone: str | None
    website: str | None
    maps_url: str | None
    rating: float | None
    review_count: int
    photo_count: int
    has_opening_hours: bool
    score: int
    signals: list[SignalId]
    reasons: str
    contact_ways: list[ResultContactWay]


def reason_sentence(parts: Sequence[str], empty_text: str) -> str:
    if not parts:
        return empty_text
    joined = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} und {parts[-1]}"
    return f"{joined[:1].upper()}{joined[1:]}."


def assess(places: Sequence[ProspectPlace], criteria: ProspectCriteria) -> list[ProspectResult]:
    open_places = [place for place in places if place.business_status not in CLOSED_STATUSES]
    median = statistics.median_low([place.review_count for place in open_places] or [0])
    scored = [_result(place, median, criteria) for place in open_places]
    scored.sort(key=lambda result: (-result.score, result.review_count, result.name.casefold()))
    return [result.model_copy(update={"rank": rank}) for rank, result in enumerate(scored, 1)]


def _signals(place: ProspectPlace, median: int, criteria: ProspectCriteria) -> list[SignalId]:
    limits = criteria.thresholds
    found: list[SignalId] = []
    if not place.website:
        found.append(SignalId.NO_WEBSITE)
    if not place.has_opening_hours:
        found.append(SignalId.NO_OPENING_HOURS)
    if not place.phone:
        found.append(SignalId.NO_PHONE)
    if place.photo_count == 0:
        found.append(SignalId.NO_PHOTOS)
    elif place.photo_count < limits.few_photos_below:
        found.append(SignalId.FEW_PHOTOS)
    if place.review_count == 0:
        found.append(SignalId.NO_REVIEWS)
    elif (
        median >= limits.few_reviews_min_median
        and place.review_count < limits.few_reviews_share * median
    ):
        found.append(SignalId.FEW_REVIEWS)
    return found


def _result(place: ProspectPlace, median: int, criteria: ProspectCriteria) -> ProspectResult:
    signals = _signals(place, median, criteria)
    values = {"photos": place.photo_count, "reviews": place.review_count, "median": median}
    parts = [criteria.signals[signal].text.format(**values) for signal in signals]
    address = find_address([part.strip() for part in place.formatted_address.split(",")])
    return ProspectResult(
        rank=0,
        place_id=place.place_id,
        name=place.name,
        address=place.formatted_address,
        street=address.get("street", ""),
        postal_code=address.get("postal_code", ""),
        city=address.get("city", ""),
        phone=place.phone,
        website=place.website,
        maps_url=place.maps_url,
        rating=place.rating,
        review_count=place.review_count,
        photo_count=place.photo_count,
        has_opening_hours=place.has_opening_hours,
        score=sum(criteria.signals[signal].points for signal in signals),
        signals=signals,
        reasons=reason_sentence(parts, criteria.no_signal_text),
        contact_ways=_contact_ways(
            criteria.contact_ways, bool(address.get("street")), place.phone is not None
        ),
    )


def _contact_ways(
    ways: Sequence[ContactWay], has_address: bool, has_phone: bool
) -> list[ResultContactWay]:
    available = {"address": has_address, "phone": has_phone}
    return [
        ResultContactWay(channel=way.channel, label=way.label, status=way.status, note=way.note)
        for way in ways
        if way.needs is None or available[way.needs]
    ]
