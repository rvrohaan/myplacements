"""Spoken-answer delivery: counted, not judged, so it is the same every time."""

from app.services.delivery import count_fillers, metrics


def test_multi_word_fillers_count_once():
    assert count_fillers("You know, I mean, um, it was you know hard") == {"you know": 2, "i mean": 1, "um": 1}


def test_like_is_not_a_filler():
    # "I'd like to join" is a real sentence; a transcript can't tell the two apart.
    assert count_fillers("I would like to join a team I like") == {}


def test_fillers_are_whole_words():
    assert count_fillers("Ermine and umbrella were basically fine") == {"basically": 1}


def test_a_comfortable_answer_scores_well():
    text = " ".join(["word"] * 140)  # 140 words in one minute
    m = metrics(text, 60)
    assert m["wpm"] == 140 and m["pace"] == "good"
    assert m["score"] == 100
    assert m["tips"] == ["Good pace and very few fillers. Keep it up."]


def test_rushing_and_fillers_cost_points_and_say_why():
    text = " ".join(["um point"] * 110)  # 220 words in 60s, half of them fillers
    m = metrics(text, 60)
    assert m["pace"] == "fast" and m["filler_count"] == 110
    assert m["score"] < 50
    assert any("Slow down" in t for t in m["tips"])
    assert any('"um"' in t for t in m["tips"])


def test_a_very_short_answer_is_flagged():
    m = metrics("I am a team player and hard working", 8)
    assert any("Under 20 seconds" in t for t in m["tips"])
