"""Coding practice: every problem's tests are right (checked against reference
solutions here), and a student's saved work is theirs alone."""

import json

import pytest

from app.services import coding

URL = "/api/portal/coding"

REFERENCE = {
    "sum-of-digits": "def digit_sum(n):\n    return sum(int(c) for c in str(n))",
    "count-vowels": "def count_vowels(s):\n    return sum(c in 'aeiouAEIOU' for c in s)",
    "palindrome": "def is_palindrome(s):\n    t = [c.lower() for c in s if c.isalnum()]\n    return t == t[::-1]",
    "fizzbuzz": ("def fizzbuzz(n):\n    return ['FizzBuzz' if i % 15 == 0 else 'Fizz' if i % 3 == 0 else 'Buzz' if i % 5 == 0"
                 " else str(i) for i in range(1, n + 1)]"),
    "missing-number": "def missing_number(nums):\n    n = len(nums)\n    return n * (n + 1) // 2 - sum(nums)",
    "second-largest": "def second_largest(nums):\n    u = sorted(set(nums))\n    return u[-2] if len(u) > 1 else None",
    "run-length": ("def encode(s):\n    import itertools\n"
                   "    return ''.join(f'{k}{len(list(g))}' for k, g in itertools.groupby(s))"),
    "balanced-brackets": ("def is_balanced(s):\n    st = []\n    pairs = {')': '(', ']': '[', '}': '{'}\n    for c in s:\n"
                          "        if c in pairs:\n            if not st or st.pop() != pairs[c]:\n                return False\n"
                          "        else:\n            st.append(c)\n    return not st"),
    "merge-sorted": "def merge(a, b):\n    return sorted(a + b)",
    "pair-sum": ("def pair_sum(nums, target):\n    seen = {}\n    for j, v in enumerate(nums):\n"
                 "        if target - v in seen:\n            return [seen[target - v], j]\n        seen.setdefault(v, j)"),
    "binary-search": "def search(nums, target):\n    return nums.index(target) if target in nums else -1",
    "max-subarray": ("def max_subarray(nums):\n    best = cur = nums[0]\n    for v in nums[1:]:\n"
                     "        cur = max(v, cur + v)\n        best = max(best, cur)\n    return best"),
    "longest-unique": ("def longest_unique(s):\n    last, start, best = {}, 0, 0\n    for i, c in enumerate(s):\n"
                       "        if last.get(c, -1) >= start:\n            start = last[c] + 1\n        last[c] = i\n"
                       "        best = max(best, i - start + 1)\n    return best"),
    "rotate-grid": "def rotate(grid):\n    return [list(r) for r in zip(*grid[::-1])]",
    "anagrams": ("def is_anagram(a, b):\n    f = lambda s: sorted(s.replace(' ', '').lower())\n    return f(a) == f(b)"),
    "climb-stairs": "def climb(n):\n    a, b = 1, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a",
}


def test_every_problem_has_a_reference_solution():
    assert set(REFERENCE) == {p["slug"] for p in coding.PROBLEMS}


@pytest.mark.parametrize("p", coding.PROBLEMS, ids=lambda p: p["slug"])
def test_the_tests_are_right(p):
    ns: dict = {}
    exec(REFERENCE[p["slug"]], ns)
    fn = ns[p["function"]]
    for t in p["tests"]:
        got = json.loads(json.dumps(fn(*t["args"])))
        assert got == t["expected"], (p["slug"], t)
    assert len(p["tests"]) >= 3 and p["function"] in p["starter"]["python"] and p["function"] in p["starter"]["javascript"]


def test_saving_work_and_solving(make_client, auth, db, rit, bmsce):
    c, h = make_client("rit"), auth(rit.student.user)
    listed = c.get(URL, headers=h).json()
    assert listed["total"] == len(coding.PROBLEMS) and listed["solved"] == 0
    assert [p["difficulty"] for p in listed["problems"]] == sorted((p["difficulty"] for p in listed["problems"]),
                                                                   key=coding.ORDER.get)
    p = c.get(f"{URL}/pair-sum", headers=h).json()
    n = len(p["tests"])
    assert p["saved"] == {}
    half = c.put(f"{URL}/pair-sum/attempt", headers=h, json={"language": "python", "code": "x", "passed": 1, "total": n})
    assert half.status_code == 200 and half.json()["saved"]["python"]["solved"] is False
    done = c.put(f"{URL}/pair-sum/attempt", headers=h, json={"language": "python", "code": "y", "passed": n, "total": n}).json()
    assert done["saved"]["python"] == {**done["saved"]["python"], "code": "y", "solved": True}
    # A later broken edit keeps it solved.
    c.put(f"{URL}/pair-sum/attempt", headers=h, json={"language": "python", "code": "z", "passed": 0, "total": n})
    assert c.get(URL, headers=h).json()["solved"] == 1
    assert c.put(f"{URL}/pair-sum/attempt", headers=h, json={"language": "python", "code": "z", "passed": 9, "total": 3}).status_code == 422
    assert c.put(f"{URL}/pair-sum/attempt", headers=h, json={"language": "ruby", "code": "z", "passed": 0, "total": n}).status_code == 422
    assert c.get(f"{URL}/no-such", headers=h).status_code == 404
    other = make_client("bmsce").get(f"{URL}/pair-sum", headers=auth(bmsce.student.user)).json()
    assert other["saved"] == {}
