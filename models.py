"""
Core data model for the meal-planner engine.

A Recipe is the same shape the recipe-log artifact stores, so this engine's
output can round-trip straight into it later.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Ingredient:
    name: str                  # canonical lookup key, e.g. "chicken breast"
    amount: float               # numeric quantity
    unit: str                   # "g", "ml", "tsp", "tbsp", "cup", "each", ...
    flavour_critical: bool = False   # True = don't auto-substitute (signature ingredient)
    note: Optional[str] = None


@dataclass
class Macros:
    calories: float = 0.0
    protein_g: float = 0.0
    carbs_g: float = 0.0
    fat_g: float = 0.0
    fibre_g: float = 0.0
    # names of the fields above that the source didn't publish at all (so
    # their 0.0 means "unknown", not "zero") — set by the scrapers/parsers
    missing_fields: list[str] = field(default_factory=list, compare=False, repr=False)

    def __add__(self, other: "Macros") -> "Macros":
        return Macros(
            calories=self.calories + other.calories,
            protein_g=self.protein_g + other.protein_g,
            carbs_g=self.carbs_g + other.carbs_g,
            fat_g=self.fat_g + other.fat_g,
            fibre_g=self.fibre_g + other.fibre_g,
        )

    def round(self, n=1) -> "Macros":
        return Macros(
            calories=round(self.calories, 0),
            protein_g=round(self.protein_g, n),
            carbs_g=round(self.carbs_g, n),
            fat_g=round(self.fat_g, n),
            fibre_g=round(self.fibre_g, n),
        )


@dataclass
class Recipe:
    title: str
    source: str
    servings: int
    ingredients: list[Ingredient] = field(default_factory=list)
    method_steps: list[str] = field(default_factory=list)
    stuffing_stage_index: Optional[int] = None  # index in method_steps where a "fork" is possible
    # macros as published by the source, PER SERVING — treated as ground truth
    # baseline; substitutions apply as deltas on top of this rather than a
    # full from-scratch recompute (publisher figures are usually more
    # trustworthy than a generic per-100g table for a whole finished dish).
    published_macros_per_serving: Optional[Macros] = None
