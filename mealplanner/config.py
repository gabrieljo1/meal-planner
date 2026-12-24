# Set your bodyweight in kg — the protein/fat targets in targets.py scale
# directly off this number. Override per-run with --weight-kg if needed.
WEIGHT_KG = 75  # example value

# Per the nutrition research session: 1.8-2.2 g/kg protein, >=30g fibre/day
# flat (not weight-scaled), 0.8-1.0 g/kg fat minimum.
PROTEIN_G_PER_KG_RANGE = (1.8, 2.2)
FAT_G_PER_KG_MIN = 0.8
# upper end of that 0.8-1.0 range — only used by plan_day.py's recipe
# picker as a soft ceiling (prefers leaner days), not a hard target
FAT_G_PER_KG_MAX = 1.0
FIBRE_G_PER_DAY_MIN = 30.0
