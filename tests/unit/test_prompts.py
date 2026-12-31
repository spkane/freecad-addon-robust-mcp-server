"""Tests for FreeCAD Robust MCP prompts."""

from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest


class TestFreecadPrompts:
    """Tests for FreeCAD Robust MCP prompts."""

    @pytest.fixture
    def mock_mcp(self) -> MagicMock:
        """Create a mock MCP server that captures prompt registrations."""
        mcp = MagicMock()
        mcp._registered_prompts = {}

        def prompt_decorator() -> Callable[[Callable[..., Any]], Callable[..., Any]]:
            def wrapper(func: Callable[..., Any]) -> Callable[..., Any]:
                mcp._registered_prompts[func.__name__] = func
                return func

            return wrapper

        mcp.prompt = prompt_decorator
        return mcp

    @pytest.fixture
    def mock_bridge(self) -> AsyncMock:
        """Create a mock FreeCAD bridge."""
        return AsyncMock()

    @pytest.fixture
    def register_prompts(
        self, mock_mcp: MagicMock, mock_bridge: AsyncMock
    ) -> dict[str, Callable[..., Any]]:
        """Register prompts and return the registered functions."""
        from freecad_mcp.prompts.freecad import register_prompts

        async def get_bridge() -> AsyncMock:
            return mock_bridge

        register_prompts(mock_mcp, get_bridge)
        return mock_mcp._registered_prompts

    # =========================================================================
    # freecad_startup prompt tests
    # =========================================================================

    @pytest.mark.asyncio
    async def test_freecad_startup_returns_guidance(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_startup should return essential startup guidance."""
        prompt_startup = register_prompts["freecad_startup"]
        result = await prompt_startup()

        # Should be a non-empty string
        assert isinstance(result, str)
        assert len(result) > 100

        # Should contain key sections
        assert "Session Checklist" in result or "Session Initialized" in result
        assert "Critical Rules" in result
        assert "Quick Reference" in result
        for guidance in (result, await register_prompts["freecad_guidance"]()):
            assert "prepare_operation" in guidance
            assert "freecad-mcp.org/operationId" in guidance
            assert "get_operation_status" in guidance
            assert "get_operation_result" in guidance and "next_offset" in guidance
            assert "cancel_operation" in guidance

    @pytest.mark.asyncio
    async def test_freecad_startup_contains_validation_guidance(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_startup should mention validation tools."""
        prompt_startup = register_prompts["freecad_startup"]
        result = await prompt_startup()

        # Should mention validation
        assert "validate" in result.lower()
        assert "safe_execute" in result or "undo" in result

    @pytest.mark.asyncio
    async def test_freecad_startup_contains_partdesign_guidance(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_startup should contain PartDesign workflow guidance."""
        prompt_startup = register_prompts["freecad_startup"]
        result = await prompt_startup()

        # Should mention PartDesign workflow
        assert "Body" in result
        assert "create_sketch" in result or "sketch" in result.lower()
        assert "pad_sketch" in result or "pad" in result.lower()
        assert "`committed`" in result and "missed Pocket is rolled back" in result

    async def test_startup_spreadsheet_guidance(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """Clients should retain both parts of a computed quantity."""
        result = await register_prompts["freecad_startup"]()
        assert "spreadsheet_get_aliases" in result and "spreadsheet_get_cell" in result
        assert "`computed`" in result and "`value` and `unit`" in result

    @pytest.mark.asyncio
    async def test_freecad_startup_mentions_gui_headless(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_startup should mention GUI vs headless modes."""
        prompt_startup = register_prompts["freecad_startup"]
        result = await prompt_startup()

        # Should mention GUI/headless considerations
        assert "GUI" in result or "gui" in result
        assert "headless" in result.lower() or "screenshot" in result.lower()

    # =========================================================================
    # freecad_guidance prompt tests
    # =========================================================================

    @pytest.mark.asyncio
    async def test_freecad_guidance_general(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='general' should return general guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="general")

        assert isinstance(result, str)
        assert len(result) > 100
        # Should have general guidance content
        assert "Before Starting" in result or "Key Principles" in result

    @pytest.mark.asyncio
    async def test_freecad_guidance_partdesign(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='partdesign' should return PartDesign guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="partdesign")

        assert isinstance(result, str)
        # Should have PartDesign-specific content
        assert "Body" in result
        assert "create_partdesign_body" in result or "PartDesign" in result

    @pytest.mark.asyncio
    async def test_freecad_guidance_sketching(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='sketching' should return sketch guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="sketching")

        assert isinstance(result, str)
        # Should have sketching-specific content
        assert "sketch" in result.lower()
        assert "rectangle" in result.lower() or "circle" in result.lower()
        assert "create_hole" in result and "add_sketch_circle" in result
        assert "FreeCAD 1.0.2" in result

    @pytest.mark.asyncio
    async def test_freecad_guidance_boolean(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='boolean' should return boolean guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="boolean")

        assert isinstance(result, str)
        # Should have boolean-specific content
        assert "fuse" in result.lower() or "cut" in result.lower()
        assert "boolean" in result.lower()

    @pytest.mark.asyncio
    async def test_freecad_guidance_export(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='export' should return export guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="export")

        assert isinstance(result, str)
        # Should have export-specific content
        assert "STEP" in result or "STL" in result
        assert "export" in result.lower()

    @pytest.mark.asyncio
    async def test_freecad_guidance_debugging(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='debugging' should return debug guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="debugging")

        assert isinstance(result, str)
        # Should have debugging-specific content
        assert "console" in result.lower() or "error" in result.lower()
        assert "validate" in result.lower() or "inspect" in result.lower()

    @pytest.mark.asyncio
    async def test_freecad_guidance_validation(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with task_type='validation' should return validation guidance."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="validation")

        assert isinstance(result, str)
        # Should have validation-specific content
        assert "validate_object" in result or "validate_document" in result
        assert "safe_execute" in result or "undo" in result.lower()

    @pytest.mark.asyncio
    async def test_freecad_guidance_unknown_type_falls_back_to_general(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with unknown task_type should fall back to general."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance(task_type="unknown_type")

        # Should return the general guidance as fallback
        general_result = await prompt_guidance(task_type="general")
        assert result == general_result

    @pytest.mark.asyncio
    async def test_freecad_guidance_default_is_general(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance with no task_type should default to general."""
        prompt_guidance = register_prompts["freecad_guidance"]
        result = await prompt_guidance()

        general_result = await prompt_guidance(task_type="general")
        assert result == general_result

    # =========================================================================
    # Test that all expected prompts are registered
    # =========================================================================

    def test_startup_prompt_is_registered(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_startup prompt should be registered."""
        assert "freecad_startup" in register_prompts

    def test_guidance_prompt_is_registered(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """freecad_guidance prompt should be registered."""
        assert "freecad_guidance" in register_prompts

    def test_design_part_prompt_is_registered(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """design_part prompt should be registered."""
        assert "design_part" in register_prompts

    def test_create_sketch_guide_prompt_is_registered(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """create_sketch_guide prompt should be registered."""
        assert "create_sketch_guide" in register_prompts

    def test_boolean_operations_guide_prompt_is_registered(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """boolean_operations_guide prompt should be registered."""
        assert "boolean_operations_guide" in register_prompts

    @pytest.mark.asyncio
    async def test_prompt_operation_limits(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """Explain availability and recovery before recommending execution."""
        startup = await register_prompts["freecad_startup"]()
        validation = await register_prompts["freecad_guidance"]("validation")
        for response in (startup, validation):
            assert "FREECAD_ALLOW_UNSAFE_CODE=true" in response
            assert "GUI/socket" in response
            assert "get_undo_redo_status()" in response
            assert "file writes" in response
        assert "freecad_guidance" in startup
        assert 'result["valid"]' in validation
        assert "objects_with_errors" in validation
        assert "overall_valid" not in validation

    @pytest.mark.asyncio
    async def test_modeling_prompt_parameters(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """Examples should use the tool's internal names and plane identifiers."""
        for response in (
            await register_prompts["boolean_operations_guide"](),
            await register_prompts["freecad_guidance"]("boolean"),
        ):
            assert 'object1_name="Box"' in response
            assert 'object2_name="Cylinder"' in response
            assert "object1=" not in response
            assert "solid_count" in response and "volume_removed" in response
            assert "Finish open transactions" in response
            assert "already have rolled back" in response
        part = await register_prompts["freecad_guidance"]("partdesign")
        assert "XY, XZ and YZ as aliases" in part
        sketch = await register_prompts["create_sketch_guide"]("polygon", "XZ")
        assert 'plane="XZ_Plane"' in sketch
        assert "attached_to" in sketch and "normal" in sketch and "origin" in sketch
        assert "unique across the document" in sketch
        assert "add_sketch_polygon" in sketch
        assert "revolution_sketch" in sketch
        circle = await register_prompts["create_sketch_guide"]("circle")
        assert "center_x" in circle and "center_y" in circle

    @pytest.mark.asyncio
    async def test_file_prompt_examples(
        self, register_prompts: dict[str, Callable[..., Any]]
    ) -> None:
        """Use actual template arguments and avoid exporting the wrong format."""
        macro = await register_prompts["macro_development"]()
        assert 'template="part"' in macro
        assert 'name="MyPartMacro"' in macro
        assert "template_name=" not in macro
        export = await register_prompts["export_guide"]("3mf")
        assert "export_3mf" in export
        assert "output.3mf" in export
        assert "headless" in export
        assert "size_bytes" in export and "object_count" in export
        assert "export_step" not in await register_prompts["export_guide"]("unknown")
        assert "import_step" not in await register_prompts["import_guide"]("unknown")
