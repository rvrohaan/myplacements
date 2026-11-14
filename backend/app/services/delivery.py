"""How a spoken answer was delivered, measured from its transcript and length.

Deterministic on purpose. The model judges *what* was said; pace and filler
words are counted, not judged, so the same answer always gets the same delivery
numbers and a student can watch them move.

The transcript comes from the browser's speech recognition, which drops or
mishears some words, so these are approximations, and the page says so. They are
still good enough for the two things that most often sink a spoken answer:
rushing, and "um, like, basically".
"""

import re

#: Words and phrases that fill silence without adding meaning. Multi-word ones
#: are matched first so "you know" is one filler, not two words.
FILLERS = (
    "you know", "i mean", "kind of", "sort of",
    "um", "umm", "uh", "uhh", "er", "erm", "basically", "actually", "literally", "so yeah",
)
# "like" is deliberately absent: "I'd like to join your team" is not a filler,
# and a transcript can't tell the two apart.

# Comfortable interview pace, words per minute.
SLOW_WPM = 105
FAST_WPM = 170


def _words(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z']+", text.lower())


def count_fillers(text: str) -> dict[str, int]:
    lowered = " " + " ".join(_words(text)) + " "
    counts: dict[str, int] = {}
    for f in sorted(FILLERS, key=len, reverse=True):
        pattern = f" {f} "
        n = 0
        while pattern in lowered:
            lowered = lowered.replace(pattern, " ", 1)
            n += 1
        if n:
            counts[f] = n
    return counts


def metrics(transcript: str, duration_seconds: float) -> dict:
    words = len(_words(transcript))
    minutes = max(duration_seconds, 1) / 60
    wpm = round(words / minutes) if words else 0
    fillers = count_fillers(transcript)
    filler_total = sum(fillers.values())
    per_100 = round(filler_total / words * 100, 1) if words else 0.0

    if wpm < SLOW_WPM:
        pace = "slow"
    elif wpm > FAST_WPM:
        pace = "fast"
    else:
        pace = "good"

    # 100 for a comfortable pace and almost no fillers; points off for each.
    score = 100
    if pace == "slow":
        score -= min(25, (SLOW_WPM - wpm) // 2)
    elif pace == "fast":
        score -= min(25, (wpm - FAST_WPM) // 2)
    score -= min(40, int(per_100 * 5))
    if duration_seconds < 20:
        score -= 15  # a spoken answer under 20 seconds rarely says enough
    score = max(0, score)

    tips = []
    if pace == "fast":
        tips.append(f"You spoke at about {wpm} words a minute. Slow down to 130-160 so each point lands.")
    elif pace == "slow":
        tips.append(f"About {wpm} words a minute. Aim for 120-150; long pauses can read as uncertainty.")
    if per_100 >= 3:
        top = max(fillers, key=fillers.get)
        tips.append(f"{filler_total} filler words (most often \"{top}\"). Pause silently instead.")
    if duration_seconds < 20:
        tips.append("Under 20 seconds. Most answers need 45-90 seconds to give an example.")
    if not tips:
        tips.append("Good pace and very few fillers. Keep it up.")

    return {
        "duration_seconds": round(duration_seconds),
        "words": words,
        "wpm": wpm,
        "pace": pace,
        "fillers": fillers,
        "filler_count": filler_total,
        "fillers_per_100_words": per_100,
        "score": score,
        "tips": tips,
    }
