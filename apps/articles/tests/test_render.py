"""Markdown to safe HTML: no raw HTML, no foreign images or schemes, one h1 per page, real image sizes."""

from types import SimpleNamespace

from apps.articles.render import render_body

IMAGE = SimpleNamespace(
    width=800, height=600, alt="", largest=lambda: "/media/a.webp", srcset=lambda: "/media/a-400.webp 400w"
)


def test_raw_html_and_dangerous_links_never_reach_the_page():
    html = render_body("<script>alert(1)</script>\n\n[x](javascript:alert(1)) و [y](https://evil.example/p)").html

    assert "<script>" not in html
    assert 'href="javascript' not in html
    assert 'rel="noopener noreferrer"' in html  # an outside link is marked


def test_internal_links_stay_plain():
    assert "rel=" not in render_body("[محصول](/p/1/x/)").html


def test_only_library_images_render_and_they_keep_their_real_size():
    kept = render_body('![توضیح](img:7 "کپشن")', {7: IMAGE}).html
    assert 'width="800" height="600"' in kept and 'loading="lazy"' in kept and "<figcaption>کپشن" in kept

    assert "<img" not in render_body("![x](https://evil.example/a.png)").html  # outside image
    assert "<img" not in render_body("![x](img:99)", {7: IMAGE}).html  # deleted image


def test_the_page_keeps_a_single_h1_and_headings_feed_the_table_of_contents():
    result = render_body("# الف\n\nمتن\n\n### ب")

    assert "<h1" not in result.html
    assert [item["level"] for item in result.toc] == [2, 3]
    assert all(item["id"] for item in result.toc)


def test_digits_are_persian_on_screen_and_tables_scroll_inside_their_frame():
    html = render_body("قیمت 12 تومان\n\n| a | b |\n| --- | --- |\n| 1 | 2 |").html

    assert "۱۲" in html
    assert 'class="article-table"' in html
