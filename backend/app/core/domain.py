"""Allowed values used across the API, MCP tools and agent. The database checks mirror these."""
from typing import Literal

Diet = Literal["veg", "eggetarian", "jain", "nonveg"]
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
City = Literal["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
Area = Literal["Central", "North", "South", "East", "West"]