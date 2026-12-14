import re
from dataclasses import dataclass
from enum import StrEnum


class System(StrEnum):
    WORDPRESS = "wordpress"
    BUSINESS_PROFILE = "business_profile"
    MANUAL = "manual"


class WordPressType(StrEnum):
    PAGE = "page"
    POST = "post"


class WordPressField(StrEnum):
    TITLE = "title"
    CONTENT = "content"
    EXCERPT = "excerpt"
    META_TITLE = "meta_title"
    META_DESCRIPTION = "meta_description"
    SCHEMA = "schema"


class ProfileField(StrEnum):
    NAME = "name"
    DESCRIPTION = "description"
    PHONE = "phone"
    WEBSITE = "website"
    REVIEW_REPLY = "review_reply"


WORDPRESS_PATTERN = re.compile(
    r"^wordpress:(?P<type>page|post):(?P<id>[1-9][0-9]{0,11}):(?P<field>[a-z_]+)$"
)
PROFILE_PATTERN = re.compile(r"^business_profile:(?P<field>name|description|phone|website)$")
REVIEW_PATTERN = re.compile(r"^business_profile:review:(?P<id>[A-Za-z0-9_-]{1,200}):reply$")
MANUAL_PATTERN = re.compile(r"^manual:(?P<label>\S.{0,198})$")


@dataclass(frozen=True)
class Target:
    system: System
    wordpress_type: WordPressType | None = None
    wordpress_id: int | None = None
    wordpress_field: WordPressField | None = None
    profile_field: ProfileField | None = None
    review_id: str | None = None
    label: str | None = None


def parse_target(text: str) -> Target:
    if match := WORDPRESS_PATTERN.match(text):
        try:
            field = WordPressField(match["field"])
        except ValueError as exc:
            raise ValueError(f"unknown WordPress field in target {text!r}") from exc
        return Target(
            system=System.WORDPRESS,
            wordpress_type=WordPressType(match["type"]),
            wordpress_id=int(match["id"]),
            wordpress_field=field,
        )
    if match := PROFILE_PATTERN.match(text):
        return Target(system=System.BUSINESS_PROFILE, profile_field=ProfileField(match["field"]))
    if match := REVIEW_PATTERN.match(text):
        return Target(
            system=System.BUSINESS_PROFILE,
            profile_field=ProfileField.REVIEW_REPLY,
            review_id=match["id"],
        )
    if match := MANUAL_PATTERN.match(text):
        return Target(system=System.MANUAL, label=match["label"].strip())
    raise ValueError(f"target {text!r} matches no known form")
