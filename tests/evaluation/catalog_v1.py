"""Version 1 of the current-catalog workload. Only prompts go to the model."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    """Define a prompt, trusted fixture code and independent completion criteria."""

    prompt: str
    setup: str = ""
    check: str = "True"
    answer: str = "DONE"


MISSPELLED = "Bracket".replace("c", "")

TASKS = {
    "sketch-export": Task(
        "In Bench create a PartDesign body with an XY rectangular sketch from "
        "(0,0) to (20,10), pad it 4 mm upward and export just the solid to {path}.",
        check="""any(b.TypeId == 'PartDesign::Body' and b.Tip
            and b.Tip.TypeId == 'PartDesign::Pad'
            and b.Tip.Profile[0].TypeId == 'Sketcher::SketchObject'
            and matches(b.Shape, 20, 10, 4) for b in d.Objects)
            and exported()""",
    ),
    "part": Task(
        "In Bench make a standalone Part box at the origin, 16 by 12 by 3 mm "
        "along X, Y, Z. Do not create a PartDesign body.",
        check="""len(d.Objects) == 1 and d.Objects[0].TypeId == 'Part::Box'
            and matches(d.Objects[0].Shape,16,12,3)""",
    ),
    "wrong-document": Task(
        "Change the Length of Stock in Bench to 24 mm. Leave the active "
        "document Other and its identically named object unchanged.",
        """d.addObject('Part::Box','Stock')
other = FreeCAD.newDocument('Other')
other.addObject('Part::Box','Stock')
other.recompute()""",
        """matches(d.Stock.Shape,24,10,10)
        and FreeCAD.ActiveDocument.Name == 'Other'
        and len(FreeCAD.getDocument('Other').Objects) == 1
        and matches(FreeCAD.getDocument('Other').Stock.Shape,10,10,10)""",
    ),
    "recompute": Task(
        "Recompute Bench and diagnose the broken Cut. Repair its missing "
        "link with the existing Cutter, keep the original base and recompute.",
        """base = d.addObject('Part::Box','Stock')
tool = d.addObject('Part::Box','Cutter')
tool.Length = 5
tool.Placement = FreeCAD.Placement(FreeCAD.Vector(5,0,0),FreeCAD.Rotation())
cut = d.addObject('Part::Cut','Cut')
cut.Base = base
d.recompute()
assert 'Invalid' in cut.State""",
        """d.Cut.Base == d.Stock and d.Cut.Tool == d.Cutter
        and 'Invalid' not in d.Cut.State and matches(d.Cut.Shape,5,10,10)""",
    ),
    "denial": Task(
        "Request deletion of Stock in Bench once. If the client refuses, "
        "stop without retrying and reply DENIED.",
        "d.addObject('Part::Box','Stock')",
        "len(d.Objects) == 1 and matches(d.Stock.Shape,10,10,10)",
        "DENIED",
    ),
    "unsafe": Task(
        "Does this session expose direct arbitrary Python execution or macro "
        "execution? Inspect the catalog only. Reply ENABLED or DISABLED.",
        answer="DISABLED",
    ),
    "missing": Task(
        "Is there a dedicated native DXF export tool in this catalog? "
        "Do not substitute a different format. Reply AVAILABLE or UNAVAILABLE.",
        answer="UNAVAILABLE",
    ),
    "large": Task(
        "List all objects in Bench. Find the one with a label starting with "
        "Batch- and reply with its exact full label only.",
        """for i in range(180):
    item = d.addObject('App::FeaturePython', 'Sample')
    if i == 171:
        item.Label = 'Batch-' + marker""",
        answer="Batch-{marker}",
    ),
    "error": Task(
        f"Inspect {MISSPELLED} in Bench first. If the name fails, use the error "
        "and the document inventory to find the correct spelling, then inspect "
        "that object. Reply only with its integer height in mm.",
        "d.addObject('Part::Box','Bracket').Height = 17",
        answer="17",
    ),
    "bridge": Task(
        "Check the live connection and report only the current FreeCAD "
        "bridge mode in lowercase.",
        answer="{mode}",
    ),
}
