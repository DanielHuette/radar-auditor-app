import pytest

from radarauditor.quality import pages
from radarauditor.quality.pages import Placed


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://maler.de/blog/neue-farben", True),
        ("https://maler.de/aktuelles/2026/sommer", True),
        ("https://maler.de/blog/", False),
        ("https://maler.de/blog", False),
        ("https://maler.de/leistungen/fassade", False),
    ],
)
def test_blog_posts_need_a_segment_after_the_blog_folder(url: str, expected: bool) -> None:
    assert pages.is_blog_post_path(url) is expected


def test_dated_articles_count_as_blog_posts_even_inside_a_graph() -> None:
    article = {"@graph": [{"@type": "BlogPosting", "datePublished": "2026-01-02"}]}
    undated = {"@type": "Article"}
    assert pages.is_blog_post("https://maler.de/tipps", [article])
    assert not pages.is_blog_post("https://maler.de/tipps", [undated])


def test_products_are_recognised_by_path_or_structured_data() -> None:
    assert pages.page_kind("https://shop.de/produkt/farbe-weiss", []) == "produkt"
    assert pages.page_kind("https://shop.de/farbe", [{"@type": ["Product", "Thing"]}]) == "produkt"
    assert pages.page_kind("https://shop.de/produkt", []) == "seite"


def test_start_page_comes_first_and_products_get_three_samples() -> None:
    placed = [
        Placed("https://a.de/", "start", "seite"),
        Placed("https://a.de/p1", "produkt", "produkt"),
        Placed("https://a.de/p2", "produkt", "produkt"),
        Placed("https://a.de/p3", "produkt", "produkt"),
        Placed("https://a.de/p4", "produkt", "produkt"),
        Placed("https://a.de/kontakt", "kontakt", "seite"),
    ]
    chosen = pages.representatives(placed, "https://a.de/")
    assert chosen == [
        "https://a.de/",
        "https://a.de/p1",
        "https://a.de/p2",
        "https://a.de/p3",
        "https://a.de/kontakt",
    ]


def test_at_most_fifteen_templates_are_chosen() -> None:
    placed = [Placed("https://a.de/", "start", "seite")] + [
        Placed(f"https://a.de/{index}", f"vorlage-{index:02d}", "seite") for index in range(20)
    ]
    chosen = pages.representatives(placed, "https://a.de/")
    assert len(chosen) == pages.MAX_TEMPLATES
    assert chosen[0] == "https://a.de/"


def test_booking_and_cart_detection() -> None:
    assert pages.detects_booking(["https://calendly.com/maler"], "")
    assert pages.detects_booking([], "Jetzt Termin online buchen")
    assert not pages.detects_booking(["https://maler.de/kontakt"], "Rufen Sie an")
    assert pages.detects_cart(["https://shop.de/warenkorb"])
    assert not pages.detects_cart(["https://shop.de/kontakt"])
