"""Short, opt-in sequences linked to the shared FreeCAD tool catalog."""

from freecad_mcp.tools.catalog import TOOLS, ToolSpec

WORKFLOWS: dict[str, tuple[tuple[ToolSpec, str], ...]] = {
    "sketch-to-step": (
        (
            TOOLS["list_documents"],
            "Match the requested document. Pass its internal doc_name throughout. "
            "Never substitute the active document. Stop on missing or ambiguous "
            "targets, denial, failure or uncertain edits. Do not retry.",
        ),
        (
            TOOLS["create_document"],
            "Skip unless a new document was requested. Use returned name as doc_name.",
        ),
        (
            TOOLS["list_objects"],
            "Find existing Body and sketch. Reuse their internal names.",
        ),
        (
            TOOLS["create_partdesign_body"],
            "Only for a new Body. Keep its name for sketch and export.",
        ),
        (
            TOOLS["create_sketch"],
            "Only for a new sketch. Pass body_name and requested plane. Keep its name.",
        ),
        (
            TOOLS["get_sketch_info"],
            "Before reuse check geometry and constraints. Stop if unsure.",
        ),
        (
            TOOLS["add_sketch_rectangle"],
            "Skip existing geometry. Use sketch_name and requested x, y, width "
            "and height in mm. Convert units. Honor constraints.",
        ),
        (
            TOOLS["pad_sketch"],
            "Pass sketch_name, requested length in mm and direction. Verify the solid.",
        ),
        (
            TOOLS["validate_document"],
            "Stop before export on errors or pending recompute.",
        ),
        (
            TOOLS["export_step"],
            "Use requested file_path and only the Body name in object_names. "
            "Check path, object_count=1 and size_bytes>0.",
        ),
    ),
    "recompute-recovery": (
        (
            TOOLS["validate_document"],
            "Stop on denial or uncertain edits. Use the failing doc_name. "
            "Preserve the original recompute error and "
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
