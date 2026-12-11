"""evals/avp.gbnf, the grammar for the constrained-decoding experiment.

Uses xgrammar's testing helper (eval dependency group):
uv run --group eval pytest tests/test_gbnf.py
"""

from pathlib import Path

import pytest

from avp_rag import config
from tests.test_grammar import syntax_errors

xgr_testing = pytest.importorskip("xgrammar.testing")

GRAMMAR = (Path(__file__).parents[1] / "evals" / "avp.gbnf").read_text()
DATA = sorted(config.DATA_DIR.glob("*.avp"))


def accepts(source: str) -> bool:
    return xgr_testing._is_grammar_accept_string(GRAMMAR, source)


@pytest.mark.parametrize("path", DATA, ids=lambda p: p.name)
def test_accepts_every_data_file(path):
    # Bytes as they are: CRLF line endings must be accepted too
    source = path.read_bytes().decode("utf-8")
    assert accepts(source)
    assert syntax_errors(source) == []


def test_accepts_the_tutor_example_shapes():
    source = """// Example
a1 = arr[5, 1, 4]
b = arr[]
c = arr(3, 0)
d = arr[1 to 5]

fun Sort(@init<table> array, low, high):
    for @mark<j, outline, yellow> (j = low; j < high; j += 1):
        if (array[j] > array[j + 1]):
            swap(array[j], array[j + 1])
        else if array[j] == 0:
            continue
        else:
            @log<info, "ok"> k = -j ** 2 % 3
        end if
    end for
    do:
        low += 1
    while (low < high and not_done != 0)
    for x in array:
        break
    end for
    return array
end fun

result = Sort(a1, 0, length(a1) - 1)
"""
    assert accepts(source)
    assert syntax_errors(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "x = [1, 2]\n",  # bare list literal
        "fun F(a):\n    return a\n",  # missing end fun
        "@mark<i + 1> x = 1\n",  # expression as a directive argument
        "x = arr[1, 2]\ny = arr[1, 2][0]\n",  # indexing a literal
        "x++\n",
        "x *= 2\n",
        "fun F(a):\n    return a\nendfun\n",
    ],
)
def test_rejects_what_the_app_rejects(source):
    assert not accepts(source)


# Reserved words (Pseudocode.g4 lexes them as keyword or type tokens, never ID)
# in every position that needs an identifier. Both parsers must reject them.
RESERVED_AS_ID = {
    "assignment target": "arr = 1\n",
    "parameter": "fun F(arr):\n    return arr\nend fun\n",
    "function name": "fun to(a):\n    return a\nend fun\n",
    "indexed target": "end[0] = 1\n",
    "loop variable": "a = arr[1]\nfor in in a:\n    break\nend for\n",
    "for-each source": "for x in do:\n    break\nend for\n",
    "call": "string(1)\n",
    "operand": "x = float + 1\n",
    "type name": "Integer = 1\n",
    "capitalized literal": "True = 1\n",
    "lowercase literal": "null = 1\n",
    "directive name": "@if<x> y = 1\n",
    "directive argument": "@mark<while> y = 1\n",
}


@pytest.mark.parametrize("source", RESERVED_AS_ID.values(), ids=RESERVED_AS_ID.keys())
def test_rejects_reserved_words_as_identifiers(source):
    assert syntax_errors(source) != []  # the app rejects it...
    assert not accepts(source)  # ...so constrained decoding must not produce it


# Identifiers that only start with or contain a reserved word, and the literals
# that are reserved words but valid as values. Both parsers must accept them.
NEAR_RESERVED = {
    "keyword prefixes": "arrow = 1\nformat = 2\nends = 3\nTrueish = 4\n_if = 5\n",
    "keyword-prefixed names": "fun format(Integers):\n    return Integers\nend fun\n",
    "one-letter names": "a = 1\nT = 2\nd = 3\n",
    "literals": "a = true\nb = False\nc = Null\nd = arr[1]\nd[0] = null\n",
    "literal arguments": "F(true, false)\n",
}


@pytest.mark.parametrize("source", NEAR_RESERVED.values(), ids=NEAR_RESERVED.keys())
def test_accepts_identifiers_near_reserved_words(source):
    assert syntax_errors(source) == []
    assert accepts(source)


def test_identifier_rules_are_up_to_date():
    """Re-run `uv run python -m evals.gbnf_ids` after syncing Pseudocode.g4."""
    from evals import gbnf_ids

    assert gbnf_ids.render(GRAMMAR, gbnf_ids.G4.read_text()) == GRAMMAR


def test_reserved_words_come_from_the_grammar():
    from evals import gbnf_ids

    words = set(gbnf_ids.reserved_words(gbnf_ids.G4.read_text()))
    assert {"arr", "to", "elseif", "true", "Null", "Integer", "double"} <= words
    assert "else if" not in words  # not identifier-shaped; "else" covers it
