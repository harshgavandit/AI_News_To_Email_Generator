def test_publisher_tags_are_shown_the_way_publishers_write_them():
    from collections import Counter

    from app.trending import display_tag

    assert display_tag("amazon") == "Amazon" and display_tag("ai agents") == "AI Agents"
    assert display_tag("openai", Counter({"OpenAI": 3, "openai": 1})) == "OpenAI"


def test_arxiv_subject_codes_read_as_fields():
    from app.trending import display_tag

    assert display_tag("cs.lg") == "Machine learning research" and display_tag("cs.zz") == "cs.ZZ"


def test_arxiv_tags_are_recognised_in_their_search_form():
    from collections import Counter

    from app.trending import display_tag

    assert display_tag("cs lg", Counter({"cs.lg": 4})) == "Machine learning research"
    assert display_tag("cs ai") == "AI research"
