"""What each finding code means and what to do next, in plain words (display only; verdicts and scores do not use this)."""

MEANING = {
    "MISSING": "parts of the original are not in the result",
    "COLLAPSE": "parts lost their shape",
    "EXTRA": "the result has shapes the original does not have",
    "SCALE": "the size is different from the original, often a unit mix-up",
    "SCALE_SMALL": "the whole model is slightly larger or smaller than the original",
    "OFFSET": "the model moved away from its original position",
    "ALIGN_SHIFT": "the result was shifted; it was moved back before measuring",
    "MIRROR": "the model is mirrored",
    "ROTATED": "the model is rotated",
    "HOLES": "gaps opened in the surface",
    "GAP_FILLED": "a gap or opening of the original was filled",
    "FLIP": "some faces point the wrong way",
    "INVERTED": "the visible faces point the opposite way to the original",
    "DUPLICATE": "faces lie twice in the same place",
    "DEGENERATE": "the file holds faces with no area or repeated faces; they were left out of the measurement",
    "NONMANIFOLD": "some edges are shared by more than two faces",
    "SELF_INTERSECT": "the surface cuts through itself",
    "NORMALS_LOST": "the stored shading directions are gone; the shape is not affected",
    "NORMAL_SHADING": "the shading of the surface changed",
    "CRITICAL_REGION": "edges, thin walls or small parts moved more than the rest",
    "LOW_CHAMFER": "the surface moved on average",
    "LOW_HAUSDORFF": "the largest difference at one place is big for the size of that part",
    "LOW_SMR": "too little of the surface is within the allowed distance",
    "LOW_F1": "the two surfaces do not cover each other well",
    "LOW_NORMAL": "surface directions, holes or edges changed",
    "LOW_SHAPE_VISUAL": "the outline looks different when rendered",
    "LOW_TEXTURE_VISUAL": "colors or textures look different",
    "MAX_CHECK": "a second measurement of the largest difference did not agree with the first",
    "STUDIO_TOL": "the largest difference is more than 0.5% of the size of its part; a note, it does not change the verdict",
    "TOLERANCE": "at least one place is farther from the original than your tolerance",
    "PART_MAX": "names the part with the largest difference, measured against the same part in the original",
    "TOLERANCE_BORDER": "the measured maximum is within your tolerance, but that could not be fully confirmed",
    "INFO_LOSS": "part names, hierarchy or attributes were lost",
    "ATTR_VALUE": "attribute values such as equipment tags are missing or different",
    "STEP_PROPS": "properties stored in the STEP file changed",
    "STRUCTURE": "the number of parts changed; a note, the shape score does not use it",
    "PART_MERGE": "several parts were merged into fewer",
    "PART_SPLIT": "parts were split into more pieces",
    "MASS_PROPS": "volume, center of mass or inertia changed",
    "COLLISION_IOU": "the simplified collision shape differs from the original's",
    "HIDDEN": "parts that cannot be seen from outside were removed or changed",
    "HIDDEN_EXTRA": "inner shapes that cannot be seen from outside were added",
    "UV_LOST": "texture coordinates are gone, so textures cannot be applied",
    "UV_SHIFT": "texture coordinates moved",
    "TEX_LOST": "colors or textures are gone",
    "MATERIAL_EDGE": "the borders between materials moved",
    "UNIT_CONVERTED": "the two files use different units; the result was converted before measuring",
    "UNIT_SUSPECT": "the unit looks wrong; millimetre values may be far off until you give the unit",
    "ALIGNED": "the result was aligned to the original's unit, axes and position before measuring",
    "NO_REDUCTION": "the result has more faces than the original",
    "RENDER": "the pictures could not be drawn, so the look was not scored",
}

_FIX = {   # first match wins, causes before consequences
    "UNIT_SUSPECT": "Check again with the right unit (mm, cm, m or in).",
    "SCALE": "Check the export unit (mm or m) and convert again.",
    "MIRROR": "Check the export axis settings and convert again.",
    "ROTATED": "Check the export axis settings and convert again.",
    "OFFSET": "Check the origin and coordinate settings and convert again.",
    "MISSING": "Check the export settings (hidden parts, filters, selection) and convert again.",
    "HIDDEN": "Parts that cannot be seen from outside are gone. If they were not removed on purpose, check the export settings and convert again.",
    "COLLAPSE": "Leave these parts out of the reduction, or reduce them less, and convert again.",
    "INFO_LOSS": "Export with part names, hierarchy and attributes kept.",
    "PART_MERGE": "Export each part separately instead of as one mesh.",
    "EXTRA": "Check what was added; if it was not intended, convert again.",
    "HOLES": "Reduce less around the new gaps and convert again.",
    "TEX_LOST": "Turn on color and texture export and convert again.",
    "UV_LOST": "Turn on UV export and convert again.",
}


def meaning(code):
    return MEANING.get(code, "see the full report")


def next_step(verdict, codes):
    """One line for the AI to pass on. codes: finding codes that are not notes (critical or warning) plus UNIT_SUSPECT."""
    codes = set(codes)
    fix = next((t for c, t in _FIX.items() if c in codes), None)
    if verdict == "pass":
        return "Fine to use for this purpose." + (" " + fix if "UNIT_SUSPECT" in codes else "")
    if verdict == "review":
        return "A person should look at the listed places before it is used. " + (fix or "If they matter, convert again with less reduction.")
    return "Do not use this file as it is. " + (fix or "Convert again with less reduction.") + " Then check again."
