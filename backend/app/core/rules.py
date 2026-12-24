"""Food safety rules. Search, menus and the cart all use these, so they can't disagree."""
from dataclasses import dataclass

DIET_ALLOWS: dict[str, frozenset[str]] = {
    "nonveg": frozenset({"veg", "egg", "nonveg"}),
    "eggetarian": frozenset({"veg", "egg"}),
    "veg": frozenset({"veg"}),
    "jain": frozenset({"veg"}),  # and the dish must be jain_friendly
}
DIET_STRICTNESS = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}


@dataclass(frozen=True)
class Constraints:
    diet: str
    allergens: frozenset[str]


def effective_constraints(user, diet: str | None = None, avoid: list[str] | None = None) -> Constraints:
    """Combine the profile with request-time constraints. Requests can only tighten."""
    strictest = user.diet
    if diet is not None and DIET_STRICTNESS[diet] > DIET_STRICTNESS[strictest]:
        strictest = diet
    return Constraints(diet=strictest, allergens=frozenset(user.allergens) | frozenset(avoid or []))


def violations(dish, constraints: Constraints) -> list[str]:
    """Why this dish is unsafe for these constraints. An empty list means it's allowed."""
    reasons = []
    if dish.veg_type not in DIET_ALLOWS[constraints.diet] or (
        constraints.diet == "jain" and not dish.jain_friendly
    ):
        reasons.append("diet")
    if constraints.allergens & set(dish.allergens):
        reasons.append("allergen")
    return reasons