from md2bilingual.segmenter import estimate_tokens, is_passthrough_segment, segment_markdown


def test_segment_markdown_strips_frontmatter_images_and_groups_logical_units():
    md = (
        "---\ntitle: Test\n---\n\n"
        "![Figure 1](images/ch/fig-001.png)\n\n"
        "## Intro\n\nFirst prose paragraph.\n\n"
        "<!-- formula-not-decoded -->\n\n"
        "## Toy Problem:\n\nFind a pattern.\n\nInput: Text.\n\nOutput: Count.\n\n"
        "FIGURE 1.1 Sample table.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
        "```\nPATTERNCOUNT(Text, Pattern)\n```\n"
    )
    segs = segment_markdown(md)
    assert [s.id for s in segs] == [1, 2, 3, 4]
    assert segs[0].en == "## Intro\n\nFirst prose paragraph."
    assert segs[0].passthrough is False
    assert "Input: Text." in segs[1].en and "Output: Count." in segs[1].en
    assert "| A | B |" in segs[2].en
    assert segs[3].en.startswith("```") and segs[3].passthrough is True


def test_passthrough_only_pure_code_or_dna():
    assert is_passthrough_segment("atcaatgatcaacgtaagcttctaagcatgatcaaggtgctcacacagtttatccacaac") is True
    assert is_passthrough_segment("```\nfor i in range(10):\n    print(i)\n```") is True
    assert is_passthrough_segment("116556, 149355, 151913, 152013") is True
    assert is_passthrough_segment("Our example DNA string is ATGATCAAG in Vibrio cholerae.") is False
    assert is_passthrough_segment("FIGURE 1.1 The sequence ATGATCAAG appears three times.") is False
    assert estimate_tokens("hello world test") >= 1


def test_passthrough_rejects_prose_sandwiched_between_code_fences():
    mixed = "```\nx = 1\n```\nTranslate this explanation.\n```\ny = 2\n```"
    assert is_passthrough_segment(mixed) is False
    two_pure_fences = "```\nx = 1\n```\n\n```\ny = 2\n```"
    assert is_passthrough_segment(two_pure_fences) is True

