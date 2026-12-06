"""Q-03-T03 — block validation (JSON Schema) and the rich-text sanitiser (nh3).

Acceptance: script tags are stripped; an invalid block is rejected — with every problem named
(block position and id, field, plain-language message), nothing half-valid accepted.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from numo9.website_cms import blocks
from numo9.website_cms.models import MediaAsset
from numo9.website_cms.sanitise import sanitise_html
from numo9.website_cms.validation import ContentInvalid, clean_blocks, media_ids


def example(block_type: str, **data: Any) -> dict[str, Any]:
    block: dict[str, Any] = copy.deepcopy(blocks.block_schema(block_type)["examples"][0])
    block["data"].update(data)
    return block


def problems(value: Any, **kwargs: Any) -> list[dict[str, Any]]:
    with pytest.raises(ContentInvalid) as caught:
        clean_blocks(value, **kwargs)
    return caught.value.as_list()


# ---- sanitiser ---------------------------------------------------------------------------------


def test_script_tags_are_stripped_with_their_content() -> None:
    assert sanitise_html("<p>Hello</p><script>alert('x')</script>") == "<p>Hello</p>"
    assert sanitise_html("<style>p{}</style><p>a</p>") == "<p>a</p>"
    assert sanitise_html('<iframe src="https://evil.example"></iframe>ok') == "ok"


@pytest.mark.parametrize(
    ("dirty", "clean"),
    [
        ('<p onclick="steal()">Hi</p>', "<p>Hi</p>"),
        ('<img src="x" onerror="steal()">', ""),
        ('<a href="javascript:alert(1)">x</a>', '<a rel="noopener noreferrer">x</a>'),
        ('<a href="data:text/html,x">x</a>', '<a rel="noopener noreferrer">x</a>'),
        ('<a href="http://plain.example">x</a>', '<a rel="noopener noreferrer">x</a>'),
        (
            '<a href="https://numo9.ca" target="_blank">x</a>',
            '<a href="https://numo9.ca" rel="noopener noreferrer">x</a>',
        ),
        ('<a href="/pricing">x</a>', '<a href="/pricing" rel="noopener noreferrer">x</a>'),
        ('<p style="color:red" class="big">x</p>', "<p>x</p>"),
        ('<h1>Title</h1><h2 id="faq">FAQ</h2>', 'Title<h2 id="faq">FAQ</h2>'),
        ("<!-- note --><p>x</p>", "<p>x</p>"),
        ("<svg><script>x</script></svg>y", "y"),
    ],
)
def test_sanitiser_allow_list(dirty: str, clean: str) -> None:
    assert sanitise_html(dirty) == clean
    assert sanitise_html(clean) == clean  # idempotent


def test_formatting_survives() -> None:
    html = (
        "<h2>Terms</h2><p><strong>Bold</strong> and <em>italic</em>.</p><ul><li>One</li></ul>"
        '<ol start="3"><li>Three</li></ol><blockquote>Quote</blockquote>'
        '<table><thead><tr><th scope="col">A</th></tr></thead><tbody><tr><td>1</td></tr></tbody>'
        "</table>"
    )
    assert sanitise_html(html) == html


# ---- validation --------------------------------------------------------------------------------


@pytest.mark.django_db
def test_every_example_is_accepted() -> None:
    page = [example(t) for t in blocks.BLOCK_TYPES if t != "image"]
    assert clean_blocks(page) == page


def test_rich_text_is_sanitised_on_clean() -> None:
    dirty = [
        example("rich_text", html="<p>Hi<script>alert(1)</script></p>"),
        example(
            "faq",
            items=[{"question": "Q?", "answer": '<p onmouseover="x()">A</p><script>x</script>'}],
        ),
    ]
    cleaned = clean_blocks(dirty, check_media=False)
    assert cleaned[0]["data"]["html"] == "<p>Hi</p>"
    assert cleaned[1]["data"]["items"][0]["answer"] == "<p>A</p>"
    assert dirty[0]["data"]["html"] == "<p>Hi<script>alert(1)</script></p>"  # input untouched


def test_not_a_list_and_too_many() -> None:
    assert problems({"type": "hero"})[0]["code"] == "cms.block.not_a_list"
    too_many = [example("cta", **{}) | {"id": f"cta-{n}"} for n in range(41)]
    found = problems(too_many)
    assert found[0]["code"] == "cms.block.too_many"
    assert "40 blocks at most" in found[0]["message"]


def test_unknown_type() -> None:
    found = problems([{"id": "x-1", "type": "carousel", "data": {}}])
    assert found == [
        {
            "block": 1,
            "block_id": "x-1",
            "type": "carousel",
            "field": "type",
            "code": "cms.block.unknown_type",
            "message": found[0]["message"],
        }
    ]
    assert "“carousel” isn't a block type" in found[0]["message"]


def test_invalid_block_rejected_with_every_problem_named() -> None:
    hero = example("hero")
    del hero["data"]["heading"]
    hero["data"]["primary_cta"]["href"] = "javascript:alert(1)"
    hero["data"]["tone"] = "neon"
    hero["data"]["onload"] = "x"
    cta = example("cta", heading="x" * 121)
    found = problems([example("rich_text"), hero, cta])
    by_field = {(p["block"], p["field"]): p for p in found}
    assert by_field[(2, "heading")]["code"] == "cms.block.required"
    assert by_field[(2, "heading")]["message"] == "Add the heading."
    assert by_field[(2, "primary_cta.href")]["code"] == "cms.block.bad_link"
    assert by_field[(2, "tone")]["message"] == "Choose one of: light, dark, brand."
    assert by_field[(2, "onload")]["code"] == "cms.block.unknown_field"
    assert by_field[(3, "heading")]["message"] == "Too long: 120 characters at most."
    assert all(p["block_id"] in {"hero-1", "cta-1"} for p in found)


def test_nested_paths_are_one_based() -> None:
    grid = example("feature_grid")
    grid["data"]["items"][1]["title"] = ""
    found = problems([grid])
    assert [(p["field"], p["code"]) for p in found] == [("items.2.title", "cms.block.too_short")]


def test_duplicate_ids_and_bad_id() -> None:
    found = problems([example("cta"), example("cta")])
    assert [p["code"] for p in found] == ["cms.block.duplicate_id"]
    bad = example("cta") | {"id": "Bad Id"}
    assert problems([bad])[0]["field"] == "id"


def test_comparison_needs_one_value_per_column() -> None:
    table = example("comparison")
    table["data"]["rows"][0]["values"] = [True, False, True]
    found = problems([table])
    assert found[0]["code"] == "cms.block.columns_mismatch"
    assert found[0]["field"] == "rows.1.values"


@pytest.mark.django_db
def test_media_must_exist_and_not_be_archived() -> None:
    asset = MediaAsset.objects.create(
        file_key="cms/2026/12/a/hero.png",
        filename="hero.png",
        content_type="image/png",
        size=10,
        sha256="0" * 64,
        width=10,
        height=10,
        alt_text_en="A laptop",
    )
    image = example("image", media=str(asset.public_id))
    hero = example("hero", image="00000000-0000-4000-8000-000000000009")
    found = problems([image, hero])
    assert [(p["block"], p["field"], p["code"]) for p in found] == [
        (2, "image", "cms.media.not_found")
    ]
    assert clean_blocks([image]) == [image]
    assert media_ids([image, hero]) == {str(asset.public_id), hero["data"]["image"]}
    MediaAsset.objects.filter(pk=asset.pk).update(archived_at="2026-12-01T00:00:00Z")
    assert problems([image])[0]["code"] == "cms.media.not_found"


def test_problem_messages_are_translated() -> None:
    from django.utils import translation

    hero = example("hero")
    del hero["data"]["heading"]
    with translation.override("fr-ca"):
        found = problems([hero])
    assert found[0]["message"] != "Add the heading."
