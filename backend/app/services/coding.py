"""Coding practice: problems a student solves in an editor, judged in their browser.

Each problem asks for one function. Its tests are argument lists and the
expected return value, compared as JSON, so the same tests judge Python and
JavaScript. The tests are sent to the browser with the problem: this is
practice, not an exam, and nothing here is evidence. The problems are written
for MyPlacements, in the style of campus coding rounds.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.coding import CodingAttempt
from app.models.student import Student

LANGUAGES = ("python", "javascript")
MAX_CODE = 20000


def _p(slug, title, difficulty, topics, statement, function, params, tests, *, examples=2, notes=None):
    """``params``: [(name, python type hint, js description)]."""
    py_args = ", ".join(n for n, _, _ in params)
    py = f"def {function}({py_args}):\n    # Write your code here\n    pass\n"
    js = f"function {function}({py_args}) {{\n  // Write your code here\n}}\n"
    return {"slug": slug, "title": title, "difficulty": difficulty, "topics": topics, "statement": statement,
            "notes": notes, "function": function,
            "params": [{"name": n, "type": t, "about": a} for n, t, a in params],
            "tests": [{"args": a, "expected": e} for a, e in tests], "examples": examples,
            "starter": {"python": py, "javascript": js}}


PROBLEMS: list[dict] = [
    _p("sum-of-digits", "Sum of digits", "easy", ["Math"],
       "Given a non-negative whole number n, return the sum of its digits.",
       "digit_sum", [("n", "int", "a non-negative integer")],
       [([0], 0), ([7], 7), ([1234], 10), ([9999], 36), ([1000000], 1), ([908172], 27)]),
    _p("count-vowels", "Count the vowels", "easy", ["Strings"],
       "Return how many vowels (a, e, i, o, u, in either case) the string s contains.",
       "count_vowels", [("s", "str", "a string")],
       [(["hello"], 2), ([""], 0), (["AEIOU"], 5), (["rhythm"], 0), (["Placement Season"], 6)]),
    _p("palindrome", "Readable both ways", "easy", ["Strings", "Two pointers"],
       "Return true if s reads the same forwards and backwards when you ignore case and every character "
       "that is not a letter or a digit. An empty string counts as a palindrome.",
       "is_palindrome", [("s", "str", "a string")],
       [(["Madam"], True), (["Was it a car or a cat I saw?"], True), (["placement"], False), ([""], True),
        (["12321"], True), (["ab"], False)]),
    _p("fizzbuzz", "Fizz, Buzz", "easy", ["Loops"],
       "Return a list of the numbers 1 to n as strings, except that multiples of 3 become \"Fizz\", "
       "multiples of 5 become \"Buzz\" and multiples of both become \"FizzBuzz\".",
       "fizzbuzz", [("n", "int", "a positive integer")],
       [([1], ["1"]), ([5], ["1", "2", "Fizz", "4", "Buzz"]),
        ([15], ["1", "2", "Fizz", "4", "Buzz", "Fizz", "7", "8", "Fizz", "Buzz", "11", "Fizz", "13", "14", "FizzBuzz"])]),
    _p("missing-number", "The missing roll number", "easy", ["Arrays", "Math"],
       "A list holds every whole number from 0 to n exactly once, except one, in any order. Its length is n. "
       "Return the missing number.",
       "missing_number", [("nums", "list[int]", "an array of distinct integers")],
       [([[3, 0, 1]], 2), ([[0]], 1), ([[1]], 0), ([[9, 6, 4, 2, 3, 5, 7, 0, 1]], 8), ([[0, 1, 2, 3]], 4)]),
    _p("second-largest", "Runner-up score", "easy", ["Arrays"],
       "Return the second-largest distinct value in nums. If there isn't one (every value is the same, "
       "or the list has fewer than two values), return null (None in Python).",
       "second_largest", [("nums", "list[int]", "an array of integers")],
       [([[4, 1, 9, 7]], 7), ([[5, 5, 5]], None), ([[10]], None), ([[3, 8, 8, 2]], 3), ([[-1, -5, -3]], -3), ([[]], None)]),
    _p("run-length", "Squeeze the string", "easy", ["Strings"],
       "Encode s by replacing each run of the same character with the character followed by the run's "
       "length. \"aaabcc\" becomes \"a3b1c2\". An empty string stays empty.",
       "encode", [("s", "str", "a string of letters")],
       [(["aaabcc"], "a3b1c2"), ([""], ""), (["x"], "x1"), (["aabbaa"], "a2b2a2"), (["zzzzzzzzzzzz"], "z12")]),
    _p("balanced-brackets", "Balanced brackets", "medium", ["Stacks", "Strings"],
       "s contains only the characters ( ) [ ] { }. Return true if every bracket is closed by the same kind, "
       "in the right order.",
       "is_balanced", [("s", "str", "a string of brackets")],
       [(["()[]{}"], True), (["([{}])"], True), (["(]"], False), (["([)]"], False), ([""], True), (["((("], False),
        (["}{"], False)]),
    _p("merge-sorted", "Merge two sorted lists", "easy", ["Arrays", "Two pointers"],
       "a and b are each sorted in ascending order. Return one list with every value from both, sorted.",
       "merge", [("a", "list[int]", "a sorted array"), ("b", "list[int]", "a sorted array")],
       [([[1, 4, 7], [2, 3, 9]], [1, 2, 3, 4, 7, 9]), ([[], [1]], [1]), ([[], []], []),
        ([[1, 1, 2], [1, 3]], [1, 1, 1, 2, 3]), ([[-3, 0], [-5, 10]], [-5, -3, 0, 10])]),
    _p("pair-sum", "Pair that adds up", "easy", ["Arrays", "Hashing"],
       "Exactly one pair of different positions in nums adds up to target. Return their positions "
       "[i, j] with i < j (positions start at 0).",
       "pair_sum", [("nums", "list[int]", "an array of integers"), ("target", "int", "the sum to reach")],
       [([[2, 7, 11, 15], 9], [0, 1]), ([[3, 2, 4], 6], [1, 2]), ([[3, 3], 6], [0, 1]), ([[-4, 8, 1, 10], 6], [0, 3]),
        ([[5, 1, 2, 9, 4], 13], [3, 4])],
       notes="Can you do it in one pass, without checking every pair?"),
    _p("binary-search", "Find it fast", "easy", ["Binary search"],
       "nums is sorted in ascending order and has no repeats. Return the position of target, or -1 if it isn't there.",
       "search", [("nums", "list[int]", "a sorted array"), ("target", "int", "the value to find")],
       [([[1, 3, 5, 7, 9], 7], 3), ([[1, 3, 5, 7, 9], 4], -1), ([[], 1], -1), ([[2], 2], 0),
        ([[-10, -2, 0, 4, 8, 15, 23], -10], 0), ([[-10, -2, 0, 4, 8, 15, 23], 23], 6)],
       notes="Aim for a number of steps that grows with log(n), not n."),
    _p("max-subarray", "Best stretch", "medium", ["Arrays", "Dynamic programming"],
       "Return the largest sum of any run of one or more consecutive values in nums.",
       "max_subarray", [("nums", "list[int]", "a non-empty array of integers")],
       [([[-2, 1, -3, 4, -1, 2, 1, -5, 4]], 6), ([[1]], 1), ([[-3, -1, -2]], -1), ([[5, 4, -1, 7, 8]], 23),
        ([[2, -1, 2, -1, 2]], 4)]),
    _p("longest-unique", "Longest run without repeats", "medium", ["Strings", "Sliding window"],
       "Return the length of the longest stretch of consecutive characters in s in which no character repeats.",
       "longest_unique", [("s", "str", "a string")],
       [(["abcabcbb"], 3), (["bbbbb"], 1), (["pwwkew"], 3), ([""], 0), (["abcdef"], 6), (["dvdf"], 3)]),
    _p("rotate-grid", "Turn the grid", "medium", ["Arrays", "Matrices"],
       "grid is a square list of lists. Return it turned 90 degrees clockwise.",
       "rotate", [("grid", "list[list[int]]", "a square 2-D array")],
       [([[[1, 2], [3, 4]]], [[3, 1], [4, 2]]), ([[[1]]], [[1]]),
        ([[[1, 2, 3], [4, 5, 6], [7, 8, 9]]], [[7, 4, 1], [8, 5, 2], [9, 6, 3]])]),
    _p("anagrams", "Same letters", "easy", ["Strings", "Hashing"],
       "Return true if a and b use exactly the same letters the same number of times, ignoring case and spaces.",
       "is_anagram", [("a", "str", "a string"), ("b", "str", "a string")],
       [(["listen", "silent"], True), (["Dormitory", "dirty room"], True), (["apple", "papel"], True),
        (["rat", "car"], False), (["aab", "abb"], False)]),
    _p("climb-stairs", "Ways up the stairs", "medium", ["Dynamic programming"],
       "You climb a staircase of n steps, one or two steps at a time. Return how many different ways there are to reach the top.",
       "climb", [("n", "int", "the number of steps, 1 to 45")],
       [([1], 1), ([2], 2), ([3], 3), ([5], 8), ([10], 89), ([45], 1836311903)],
       notes="The last test is large. Trying every path takes too long."),
]

_BY_SLUG = {p["slug"]: p for p in PROBLEMS}
ORDER = {"easy": 0, "medium": 1, "hard": 2}


def problem(slug: str) -> Optional[dict]:
    return _BY_SLUG.get(slug)


def _attempts(db: Session, student: Student, slug: Optional[str] = None) -> list[CodingAttempt]:
    q = db.query(CodingAttempt).filter(CodingAttempt.student_id == student.id)
    if slug:
        q = q.filter(CodingAttempt.problem_slug == slug)
    return q.all()


def listing(db: Session, student: Student) -> dict:
    mine: dict[str, dict] = {}
    for a in _attempts(db, student):
        m = mine.setdefault(a.problem_slug, {"solved": False, "tried": True})
        m["solved"] = m["solved"] or a.solved_at is not None
    items = [{"slug": p["slug"], "title": p["title"], "difficulty": p["difficulty"], "topics": p["topics"],
              "solved": mine.get(p["slug"], {}).get("solved", False), "tried": p["slug"] in mine}
             for p in sorted(PROBLEMS, key=lambda p: ORDER[p["difficulty"]])]
    return {"problems": items, "solved": sum(1 for i in items if i["solved"]), "total": len(items),
            "languages": list(LANGUAGES)}


def detail(db: Session, student: Student, p: dict) -> dict:
    saved = {a.language: {"code": a.code, "passed": a.passed, "total": a.total,
                          "solved": a.solved_at is not None, "updated_at": a.updated_at.isoformat()}
             for a in _attempts(db, student, p["slug"])}
    return {**p, "saved": saved}


def save(db: Session, student: Student, p: dict, *, language: str, code: str, passed: int, total: int) -> CodingAttempt:
    row = (db.query(CodingAttempt)
           .filter(CodingAttempt.student_id == student.id, CodingAttempt.problem_slug == p["slug"],
                   CodingAttempt.language == language).first())
    if row is None:
        row = CodingAttempt(student_id=student.id, problem_slug=p["slug"], language=language)
        db.add(row)
    row.code, row.passed, row.total = code, passed, total
    if total and passed == total and row.solved_at is None:
        row.solved_at = datetime.utcnow()
    db.commit()
    return row
