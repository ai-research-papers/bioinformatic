import pytest
import yaml

from pdf2chapters.models import (
    ChapterSpec,
    ConvertedChapter,
    deduplicate_slugs,
    filter_chapters,
    make_section_slug,
    parse_only_spec,
    render_frontmatter,
    slugify,
)


def test_slugify_basic_and_max_len():
    assert slugify("Bioinformatics Algo'ms- Vol I") == "bioinformatics-algoms-vol-i"
    assert slugify("Chapter 1: Where in the Genome?") == "chapter-1-where-in-the-genome"
    long_slug = slugify("A " + "very " * 20 + "long title", max_len=60)
    assert len(long_slug) <= 60
    assert not long_slug.endswith("-")


def test_make_section_slug_preserves_chapter_number_and_extras():
    assert (
        make_section_slug("Chapter 7: Which Animal Gave Us SARS?", "chapter", chapter=7)
        == "07-which-animal-gave-us-sars"
    )
    assert (
        make_section_slug("About the Textbook", "front_matter", extra_index=1)
        == "00-front-01-about-the-textbook"
    )
    assert (
        make_section_slug("Bibliography", "back_matter", extra_index=2)
        == "zz-back-02-bibliography"
    )


def test_deduplicate_slugs():
    specs = [
        ChapterSpec(1, 1, "chapter", "Intro", "01-intro", 1, 10),
        ChapterSpec(2, 1, "chapter", "Intro", "01-intro", 11, 20),
        ChapterSpec(3, 1, "chapter", "Intro", "01-intro", 21, 30),
    ]
    deduped = deduplicate_slugs(specs)
    assert [s.slug for s in deduped] == ["01-intro", "01-intro-2", "01-intro-3"]


def test_parse_only_spec():
    assert parse_only_spec("1") == {1}
    assert parse_only_spec("1,3,5") == {1, 3, 5}
    assert parse_only_spec("7-9") == {7, 8, 9}
    assert parse_only_spec("1, 3-5") == {1, 3, 4, 5}
    for bad in ["", "0", "-1", "5-3", "abc"]:
        with pytest.raises(ValueError):
            parse_only_spec(bad)


def test_filter_chapters_defaults_and_only():
    specs = [
        ChapterSpec(1, None, "front_matter", "Cover", "00-front-01-cover", 1, 5),
        ChapterSpec(2, 7, "chapter", "Chapter 7: SARS", "07-sars", 6, 50),
        ChapterSpec(3, 8, "chapter", "Chapter 8: Trees", "08-trees", 51, 100),
        ChapterSpec(4, None, "back_matter", "Index", "zz-back-01-index", 101, 110),
    ]
    assert [c.chapter for c in filter_chapters(specs)] == [7, 8]
    assert len(filter_chapters(specs, include_extra=True)) == 4
    assert [c.chapter for c in filter_chapters(specs, include_extra=True, only={7})] == [7]


def test_render_frontmatter():
    entry = ConvertedChapter(
        order=1,
        chapter=1,
        type="chapter",
        title="Chapter 1: Replication",
        slug="01-replication",
        markdown_file="01-replication.md",
        images_dir="images/01-replication",
        images=["images/01-replication/fig-001.png"],
        pdf_page_start=31,
        pdf_page_end=90,
        ocr_used=False,
        word_count=5000,
    )
    fm = render_frontmatter(entry, "Bioinformatics Algo'ms- Vol I.pdf")
    assert fm.startswith("---\n") and fm.endswith("---\n\n")
    parsed = yaml.safe_load(fm.strip().strip("-"))
    assert parsed["title"] == "Chapter 1: Replication"
    assert parsed["order"] == 1
    assert parsed["type"] == "chapter"
    assert parsed["chapter"] == 1
    assert parsed["pdf_pages"] == [31, 90]
    assert parsed["image_count"] == 1
