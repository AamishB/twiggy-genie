from types import SimpleNamespace

import pytest

from app.core.rules import effective_constraints, violations


def dish(veg_type="veg", jain=False, allergens=()):
    return SimpleNamespace(veg_type=veg_type, jain_friendly=jain, allergens=list(allergens))


def user(diet, allergens=()):
    return SimpleNamespace(diet=diet, allergens=list(allergens))


@pytest.mark.parametrize(
    ("diet", "veg_type", "jain", "allowed"),
    [
        ("nonveg", "nonveg", False, True),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("veg", "egg", False, False),
        ("jain", "veg", False, False),
        ("jain", "veg", True, True),
    ],
)
def test_diet_mapping(diet, veg_type, jain, allowed):
    c = effective_constraints(user(diet))
    assert (violations(dish(veg_type, jain), c) == []) is allowed


def test_request_cannot_loosen_diet():
    assert effective_constraints(user("veg"), diet="nonveg").diet == "veg"


def test_request_can_tighten_diet_and_add_allergens():
    c = effective_constraints(user("nonveg", ["egg"]), diet="jain", avoid=["peanut"])
    assert c.diet == "jain"
    assert c.allergens == {"egg", "peanut"}


def test_allergen_blocks_even_when_diet_allows():
    c = effective_constraints(user("nonveg", ["shellfish"]))
    assert violations(dish("nonveg", allergens=["shellfish"]), c) == ["allergen"]