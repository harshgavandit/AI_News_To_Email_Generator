

def test_publisher_tags_are_shown_the_way_publishers_write_them():
    from collections import Counter

    from app.trending import display_tag

    assert display_tag("amazon") == "Amazon" and display_tag("ai agents") == "AI Agents"
    assert display_tag("openai", Counter({"OpenAI": 3, "openai": 1})) == "OpenAI"
