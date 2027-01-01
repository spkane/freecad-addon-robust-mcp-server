"""Short, opt-in sequences linked to the shared FreeCAD tool catalog."""

from freecad_mcp.tools.catalog import TOOLS, ToolSpec

WORKFLOWS: dict[str, tuple[tuple[ToolSpec, str], ...]] = {
    "sketch-to-step": (
        (
            TOOLS["create_document"],
            "Start a new document. Pass its returned name as doc_name throughout. "
            "Stop on failure or denial.",
        ),
        (
            TOOLS["create_partdesign_body"],
            "Keep the returned Body name for the sketch and export.",
        ),
        (
            TOOLS["create_sketch"],
            "Set body_name to that Body and plane to XY_Plane. Keep the sketch name.",
        ),
        (
            TOOLS["add_sketch_rectangle"],
            "Pass the sketch name as sketch_name with "
            "x=0, y=0, width=100 and height=60 mm.",
        ),
        (
            TOOLS["pad_sketch"],
            "Use the same sketch_name and length=8 mm. Check the new solid.",
        ),
        (
            TOOLS["validate_document"],
            "Stop before export if diagnostics report errors or recompute is pending.",
        ),
        (
            TOOLS["export_step"],
            "Set object_names to a list containing only the Body name. Use the "
            "requested .step file_path. Check path, object_count=1 and size_bytes>0.",
        ),
    ),
    "recompute-recovery": (
        (
            TOOLS["validate_document"],
            "Use the failing doc_name. Preserve the original recompute error and "
            "diagnostics. Compare new, changed and pre_existing failures "
            "with current state.",
        ),
        (
            TOOLS["inspect_object"],
            "Follow broken_references to the source. Use its doc_name and internal "
            "object_name. Record affected_dependents before editing.",
        ),
        (
            TOOLS["edit_object"],
            "For a confirmed, supported edit, pass the same source doc_name, "
            "object_name and the approved properties. Otherwise stop for "
            "clarification. Never undo unrelated edits.",
        ),
        (
            TOOLS["inspect_object"],
            "Read back with the same source doc_name and object_name even after a "
            "failed edit. Stop on failure or mismatch.",
        ),
        (
            TOOLS["recompute_document"],
            "Pass the original failing doc_name. On failure inspect error "
            "and diagnostics instead of replaying the edit.",
        ),
        (
            TOOLS["validate_document"],
            "Use the original failing doc_name. Recheck affected dependents, "
            "broken references and recompute_needed. "
            "Report remaining failures before saving.",
        ),
    ),
}
