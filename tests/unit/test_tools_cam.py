"""Unit tests for the CAM tools module.

The CAM tools call the versioned dispatcher installed with the bridge.
"""

import ast
import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from freecad_mcp.bridge.base import ExecutionResult
from freecad_mcp.tools import cam
from freecad_mcp.tools.cam import (
    build_cam_code,
    register_cam_tools,
)

RegisteredTools = dict[str, Callable[..., Awaitable[Any]]]

MODIFYING_TOOLS = {
    "cam_create_job",
    "cam_set_stock",
    "cam_add_tool_controller",
    "cam_feeds_speeds",
    "cam_remove_tool_controller",
    "cam_add_operation",
    "cam_add_dressup",
    "cam_set_properties",
    "cam_set_operation_order",
    "cam_post_process",
    "cam_simulate",
    "cam_place_model",
}

READ_ONLY_TOOLS = {
    "cam_get_capabilities",
    "cam_list_tool_library",
    "cam_analyze_model",
    "cam_describe_type",
    "cam_get_properties",
    "cam_inspect_job",
    "cam_inspect_path",
    "cam_export_job_template",
    "cam_check_job",
    "cam_import_tool_library",
    "cam_export_tool_library",
}

# Minimal valid arguments for every tool
TOOL_ARGS: dict[str, dict[str, Any]] = {
    "cam_get_capabilities": {},
    "cam_check_job": {},
    "cam_simulate": {},
    "cam_place_model": {"rotate": {"axis": "x", "angle": 180}},
    "cam_import_tool_library": {"file_path": "/tmp/lib.fctl"},
    "cam_export_tool_library": {"library": "Default", "file_path": "/tmp/x.tbl"},
    "cam_list_tool_library": {},
    "cam_analyze_model": {"object_name": "Part"},
    "cam_create_job": {"model_objects": ["Part"], "template": ""},
    "cam_set_stock": {},
    "cam_add_tool_controller": {"tool": {"shape": "endmill"}},
    "cam_feeds_speeds": {},
    "cam_remove_tool_controller": {"tool_controller": "TC"},
    "cam_add_operation": {"op_type": "Profile"},
    "cam_add_dressup": {"dressup_type": "Tags", "base_operation": "Profile"},
    "cam_describe_type": {"type_name": "Profile"},
    "cam_get_properties": {"object_name": "Profile"},
    "cam_set_properties": {"object_name": "Profile", "values": {"Side": "Inside"}},
    "cam_set_operation_order": {"order": ["Profile"]},
    "cam_inspect_job": {},
    "cam_inspect_path": {"object_name": "Profile"},
    "cam_post_process": {"post_processor": "linuxcnc"},
    "cam_export_job_template": {"file_path": "/tmp/job_test.json"},
}


def _runtime_functions() -> set[str]:
    tree = ast.parse(_runtime_source())
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


def _called_function(code: str) -> str:
    match = re.search(r"_robust_mcp_cam_dispatch\(1, '(\w+)', _json\.loads\(", code)
    assert match, "generated code has no runtime call"
    return match.group(1)


def _payload(code: str) -> dict[str, Any]:
    match = re.search(r"_json\.loads\((.+)\)\)\n", code)
    assert match
    return json.loads(ast.literal_eval(match.group(1)))


class TestBuildCamCode:
    """Tests for the code generator shared by all CAM tools."""

    def test_checks_runtime_version_and_calls(self) -> None:
        code = build_cam_code("inspect_job", {"job_name": "Job"})
        assert "_robust_mcp_cam_dispatch(1," in code
        assert "def inspect_job(" not in code
        assert _called_function(code) == "inspect_job"
        assert _payload(code) == {"job_name": "Job"}

    def test_generated_code_is_valid_python(self) -> None:
        code = build_cam_code("add_operation", {"op_type": "Profile"}, "Add Profile")
        compile(code, "<cam>", "exec")

    def test_values_cannot_inject_code(self) -> None:
        nasty = "x')); import os; os.system('echo pwned'); (('"
        code = build_cam_code("set_properties", {"object_name": nasty}, "Set")
        assert _payload(code) == {"object_name": nasty}
        assert "os.system('echo" not in code.replace(
            repr(json.dumps({"object_name": nasty})), ""
        )

    @pytest.mark.parametrize("gui", [True, False])
    @pytest.mark.parametrize("fail", [True, False])
    def test_transaction_wraps_modifying_call(self, gui: bool, fail: bool) -> None:
        """Exercise both CAM transaction paths with a real generated dispatch."""
        code = build_cam_code("add_operation", {"doc_name": "D"}, "Add Profile")
        doc = SimpleNamespace(
            HasPendingTransaction=False,
            Transacting=False,
            UndoMode=1,
            openTransaction=MagicMock(),
            commitTransaction=MagicMock(),
            abortTransaction=MagicMock(),
            getBookedTransactionID=MagicMock(return_value=0),
        )
        booking = doc.getBookedTransactionID
        doc.openTransaction.side_effect = lambda _: setattr(booking, "return_value", 17)
        doc.commitTransaction.side_effect = doc.abortTransaction.side_effect = lambda: (
            setattr(booking, "return_value", 0)
        )
        app = SimpleNamespace(
            GuiUp=gui,
            ActiveDocument=doc,
            getDocument=MagicMock(return_value=doc),
            listDocuments=lambda: {"D": doc},
            getActiveTransaction=lambda: None,
        )
        dispatch = MagicMock(return_value={"ok": True})
        scope: dict[str, Any] = {"FreeCAD": app, "_robust_mcp_cam_dispatch": dispatch}
        if fail:
            dispatch.side_effect = ValueError("CAM failed")
            with pytest.raises(ValueError, match="CAM failed"):
                exec(code, scope)  # noqa: S102
            doc.abortTransaction.assert_called_once_with()
            doc.commitTransaction.assert_not_called()
        else:
            exec(code, scope)  # noqa: S102
            assert scope["_result_"] == {"ok": True}
            doc.commitTransaction.assert_called_once_with()
            doc.abortTransaction.assert_not_called()
        app.getDocument.assert_called_once_with("D")
        doc.openTransaction.assert_called_once_with("Add Profile")
        dispatch.assert_called_once()

    def test_transaction_uses_active_document_without_doc_name(self) -> None:
        code = build_cam_code("add_operation", {}, "Add Profile")
        assert "_txn_doc = FreeCAD.ActiveDocument" in code

    def test_version_check_comes_before_transaction(self) -> None:
        code = build_cam_code("add_operation", {}, "Add Profile")
        assert code.index("raise RuntimeError") < code.index("openTransaction")

    def test_read_only_call_has_no_transaction(self) -> None:
        assert "openTransaction" not in build_cam_code("inspect_job", {})


class TestCamTools:
    """Tests for the registered CAM tools with a mocked bridge."""

    @pytest.fixture
    def tools_and_bridge(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> tuple[RegisteredTools, AsyncMock]:
        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "false")
        registered: RegisteredTools = {}
        mcp = MagicMock()

        def tool_decorator(
            **_kwargs: Any,
        ) -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
            def wrapper(
                func: Callable[..., Awaitable[Any]],
            ) -> Callable[..., Awaitable[Any]]:
                registered[func.__name__] = func
                return func

            return wrapper

        mcp.tool = tool_decorator
        bridge = AsyncMock()
        bridge.get_active_document.return_value = SimpleNamespace(name="TestDocument")
        bridge.execute_python = AsyncMock(
            return_value=ExecutionResult(
                success=True,
                result={"ok": True},
                stdout="",
                stderr="",
                execution_time_ms=1.0,
            )
        )

        async def get_bridge() -> AsyncMock:
            return bridge

        register_cam_tools(mcp, get_bridge)
        return registered, bridge

    def test_registers_all_tools(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, _ = tools_and_bridge
        assert set(tools) == MODIFYING_TOOLS | READ_ONLY_TOOLS
        assert set(TOOL_ARGS) == set(tools)

    @pytest.mark.parametrize("tool_name", sorted(TOOL_ARGS))
    async def test_tool_calls_existing_runtime_function(
        self,
        tools_and_bridge: tuple[RegisteredTools, AsyncMock],
        tool_name: str,
        runtime: Any,
    ) -> None:
        tools, bridge = tools_and_bridge
        if tool_name == "cam_add_tool_controller":
            bridge.execute_python.side_effect = [
                ExecutionResult(
                    success=True,
                    result={"legacy": False},
                    stdout="",
                    stderr="",
                    execution_time_ms=1,
                ),
                bridge.execute_python.return_value,
            ]
        assert await tools[tool_name](**TOOL_ARGS[tool_name]) == {"ok": True}
        code = bridge.execute_python.call_args.args[0]
        assert _called_function(code) in _runtime_functions()
        assert _called_function(code) in runtime._CAM_OPERATIONS
        has_txn = "openTransaction" in code
        assert has_txn == (tool_name in MODIFYING_TOOLS)

    async def test_long_timeout_for_cam_calls(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_add_operation"](op_type="Surface")
        timeout = bridge.execute_python.call_args.kwargs["timeout_ms"]
        assert timeout == cam.CAM_TIMEOUT_MS

    async def test_default_template_is_resolved_before_review(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        from freecad_mcp.bridge.file_review import file_review_target

        tools, bridge = tools_and_bridge
        seen = []

        async def execute(code: str, **_kwargs: Any) -> ExecutionResult:
            seen.append((code, file_review_target.get()))
            value = "/tmp/job.json" if len(seen) == 1 else {"ok": True}
            return ExecutionResult(
                success=True, result=value, stdout="", stderr="", execution_time_ms=1
            )

        bridge.execute_python.side_effect = execute
        assert await tools["cam_create_job"](model_objects=["Part"]) == {"ok": True}
        assert len(seen) == 2
        assert seen[0][0] == (
            "import Path.Preferences as _cam_prefs\n"
            "_result_ = _cam_prefs.defaultJobTemplate() or ''"
        )
        assert seen[0][1] is None
        assert seen[1][1] == ("/tmp/job.json", "read", "path")
        assert _payload(seen[1][0])["template"] == "/tmp/job.json"
        assert file_review_target.get() is None

    async def test_none_arguments_are_dropped(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_add_operation"](
            op_type="Profile",
            base=[{"object": "Part", "subelements": ["Face1"]}],
            properties={"Side": "Outside"},
        )
        payload = _payload(bridge.execute_python.call_args.args[0])
        assert payload == {
            "op_type": "Profile",
            "base": [{"object": "Part", "subelements": ["Face1"]}],
            "properties": {"Side": "Outside"},
        }

    async def test_empty_base_is_kept(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_add_operation"](op_type="Profile", base=[])
        assert _payload(bridge.execute_python.call_args.args[0])["base"] == []

    async def test_failure_raises_with_last_traceback_line(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        bridge.execute_python = AsyncMock(
            return_value=ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr="",
                execution_time_ms=1.0,
                error_type="ValueError",
                error_traceback="Traceback ...\nValueError: Profile.Side: 'X' not in ['Outside', 'Inside']",
            )
        )
        with pytest.raises(ValueError, match=r"^ValueError: Profile\.Side"):
            await tools["cam_set_properties"](
                object_name="Profile", values={"Side": "X"}
            )

    @pytest.mark.parametrize(
        "message",
        [
            "Incompatible CAM interface: bridge is older",
            "CAM requires an updated Robust MCP Bridge; install it and restart FreeCAD",
        ],
    )
    async def test_incompatible_bridge_exposes_only_safe_guidance(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock], message: str
    ) -> None:
        """CAM version errors are deliberately sent to the MCP client."""
        from mcp.server.mcpserver.exceptions import ToolError

        tools, bridge = tools_and_bridge
        bridge.execute_python = AsyncMock(
            return_value=ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr="",
                execution_time_ms=1.0,
                error_type="RuntimeError",
                error_traceback=(
                    f"Traceback includes private local paths\nRuntimeError: {message}"
                ),
            )
        )
        with pytest.raises(ToolError, match=message) as exc:
            await tools["cam_get_capabilities"]()
        assert "private local paths" not in str(exc.value)

    async def test_describe_type_passes_type_as_type(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_describe_type"](type_name="Tags", kind="dressup")
        payload = _payload(bridge.execute_python.call_args.args[0])
        assert payload["type"] == "Tags"
        assert payload["kind"] == "dressup"

    async def test_post_process_passes_use_job_output(
        self,
        tools_and_bridge: tuple[RegisteredTools, AsyncMock],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from types import SimpleNamespace

        monkeypatch.setattr(
            "freecad_mcp.config.get_config",
            lambda: SimpleNamespace(allow_unreviewed_file_operations=True),
        )
        tools, bridge = tools_and_bridge
        await tools["cam_post_process"](use_job_output=True)
        code = bridge.execute_python.call_args.args[0]
        assert _payload(code)["use_job_output"] is True
        assert _called_function(code) == "post_process"
        assert "def _write_job_output(" in _runtime_source()

    @pytest.mark.parametrize(
        "arguments",
        [{"use_job_output": True}, {"output_file": "/tmp/out.nc", "split_files": True}],
    )
    async def test_unreviewable_cam_outputs_fail_closed(
        self,
        tools_and_bridge: tuple[RegisteredTools, AsyncMock],
        monkeypatch: pytest.MonkeyPatch,
        arguments: dict,
    ) -> None:
        from types import SimpleNamespace

        monkeypatch.setattr(
            "freecad_mcp.config.get_config",
            lambda: SimpleNamespace(allow_unreviewed_file_operations=False),
        )
        tools, bridge = tools_and_bridge
        with pytest.raises(ToolError, match="ReviewUnavailable"):
            await tools["cam_post_process"](**arguments)
        bridge.execute_python.assert_not_awaited()

    async def test_invalid_split_output_does_not_reserve_document(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Rejected output requests do not exhaust review reservation capacity."""
        from freecad_mcp.bridge.socket import SocketBridge

        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "false")
        registered: RegisteredTools = {}
        mcp = MagicMock()
        mcp.tool = lambda **_: (
            lambda function: registered.setdefault(function.__name__, function)
        )
        bridge = SocketBridge()
        capture = AsyncMock(return_value={"name": "Model", "path": "", "token": "x"})
        monkeypatch.setattr(bridge, "capture_review_document", capture)
        execute = AsyncMock(
            return_value=ExecutionResult(
                success=True,
                result={"ok": True},
                stdout="",
                stderr="",
                execution_time_ms=1,
            )
        )
        monkeypatch.setattr(bridge, "execute_python", execute)

        async def get_bridge() -> SocketBridge:
            return bridge

        register_cam_tools(mcp, get_bridge)
        for _ in range(33):
            with pytest.raises(ToolError, match="ReviewUnavailable"):
                await registered["cam_post_process"](output_file="/tmp/out.nc")
        capture.assert_not_awaited()
        await registered["cam_post_process"](
            output_file="/tmp/out.nc", split_files=False
        )
        capture.assert_awaited_once_with(None)

    async def test_add_operation_passes_source_operations(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_add_operation"](
            op_type="Array", source_operations=["Profile", "Pocket"]
        )
        payload = _payload(bridge.execute_python.call_args.args[0])
        assert payload["source_operations"] == ["Profile", "Pocket"]
        assert "base" not in payload

    async def test_set_stock_material_only_sends_no_kind(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_set_stock"](material="Steel-Generic")
        payload = _payload(bridge.execute_python.call_args.args[0])
        assert payload == {"material": "Steel-Generic"}

    async def test_legacy_tool_shape_review_binds_resolved_path(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        from freecad_mcp.bridge.file_review import file_review_target

        tools, bridge = tools_and_bridge
        observed = []

        async def execute(code: str, **_kwargs: Any) -> ExecutionResult:
            observed.append((code, file_review_target.get()))
            result = (
                {"legacy": True, "guard": True, "path": "/tmp/custom.fcstd"}
                if len(observed) == 1
                else {"ok": True}
            )
            return ExecutionResult(
                success=True, result=result, stdout="", stderr="", execution_time_ms=1
            )

        bridge.execute_python.side_effect = execute
        assert await tools["cam_add_tool_controller"](tool={"shape": "custom"}) == {
            "ok": True
        }
        assert observed[0][1] is None
        assert observed[1][1] == ("/tmp/custom.fcstd", "read", "path")
        assert _payload(observed[1][0])["tool"] == {
            "shape": "/tmp/custom.fcstd",
            "name": "custom",
        }
        assert _payload(observed[1][0])["doc_name"] == "TestDocument"
        assert _payload(observed[1][0])["reviewed_legacy_shape"] is True
        assert file_review_target.get() is None

    async def test_legacy_shape_resolution_preserves_symlink_parent_semantics(
        self,
        tools_and_bridge: tuple[RegisteredTools, AsyncMock],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import os
        import sys
        from types import ModuleType

        from freecad_mcp.bridge.file_review import file_review_target

        root = tmp_path / "root"
        root.mkdir()
        target_dir = tmp_path / "target"
        (target_dir / "subdir").mkdir(parents=True)
        (target_dir / "shape.fcstd").write_text("target")
        try:
            (root / "link").symlink_to(target_dir / "subdir", target_is_directory=True)
        except OSError:
            pytest.skip("Directory symlinks are unavailable on this host")
        if not await asyncio.to_thread(os.path.exists, root / "link/../shape.fcstd"):
            pytest.skip("This host resolves parent segments before symlinks")
        monkeypatch.chdir(root)
        path_package = ModuleType("Path")
        path_package.__path__ = []
        tool_package = ModuleType("Path.Tool")
        tool_package.__path__ = []
        bit_module = ModuleType("Path.Tool.Bit")
        bit_module.__dict__["findToolShape"] = lambda name: (
            name if os.path.exists(name) else None
        )
        monkeypatch.setitem(sys.modules, "Path", path_package)
        monkeypatch.setitem(sys.modules, "Path.Tool", tool_package)
        monkeypatch.setitem(sys.modules, "Path.Tool.Bit", bit_module)
        tools, bridge = tools_and_bridge
        observed = []

        async def execute(code: str, **_kwargs: Any) -> ExecutionResult:
            observed.append((code, file_review_target.get()))
            if len(observed) == 1:
                namespace: dict[str, Any] = {
                    "_robust_mcp_cam_dispatch": lambda *_args: {
                        "reviewed_legacy_tool_overrides": True
                    }
                }
                exec(compile(code, "<shape-resolution>", "exec"), namespace)  # noqa: S102
                result = namespace["_result_"]
            else:
                result = {"ok": True}
            return ExecutionResult(
                success=True, result=result, stdout="", stderr="", execution_time_ms=1
            )

        bridge.execute_python.side_effect = execute
        await tools["cam_add_tool_controller"](tool={"shape": "link/../shape"})
        reviewed = observed[1][1]
        assert reviewed is not None
        assert reviewed[0] == str(root / "link/../shape.fcstd")
        assert _payload(observed[1][0])["tool"]["shape"] == reviewed[0]

    @pytest.mark.parametrize("doc_name", [None, "Original"])
    async def test_legacy_shape_reserves_document_before_review(
        self, monkeypatch: pytest.MonkeyPatch, doc_name: str | None
    ) -> None:
        """The discovered legacy file review stays bound to its document."""
        from freecad_mcp.bridge.file_review import (
            file_review_document,
            file_review_document_token,
            file_review_target,
        )
        from freecad_mcp.bridge.socket import SocketBridge

        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "false")
        registered: RegisteredTools = {}
        mcp = MagicMock()
        mcp.tool = lambda **_: (
            lambda function: registered.setdefault(function.__name__, function)
        )
        bridge = SocketBridge()
        selected = {"name": "Original", "path": "", "token": str(123)}
        capture = AsyncMock(return_value=selected)
        monkeypatch.setattr(bridge, "capture_review_document", capture)
        calls = []

        async def execute(code: str, **_kwargs: Any) -> ExecutionResult:
            calls.append(
                (
                    code,
                    file_review_target.get(),
                    file_review_document.get(),
                    file_review_document_token.get(),
                )
            )
            result = (
                {"legacy": True, "guard": True, "path": "/tmp/custom.fcstd"}
                if len(calls) == 1
                else {"ok": True}
            )
            return ExecutionResult(
                success=True, result=result, stdout="", stderr="", execution_time_ms=1
            )

        monkeypatch.setattr(bridge, "execute_python", execute)

        async def get_bridge() -> SocketBridge:
            return bridge

        register_cam_tools(mcp, get_bridge)
        await registered["cam_add_tool_controller"](
            tool={"shape": "custom"}, doc_name=doc_name
        )
        capture.assert_awaited_once_with(doc_name)
        assert calls[1][1:] == (
            ("/tmp/custom.fcstd", "read", "path"),
            "Original",
            str(123),
        )
        assert _payload(calls[1][0])["doc_name"] == "Original"
        assert file_review_document.get() is None
        assert file_review_document_token.get() is None

    @pytest.mark.parametrize("default_template", ["", "/tmp/template.json"])
    @pytest.mark.parametrize("doc_name", [None, "Original"])
    async def test_default_cam_template_reserves_only_for_file_review(
        self,
        monkeypatch: pytest.MonkeyPatch,
        default_template: str,
        doc_name: str | None,
    ) -> None:
        """Headless no-template jobs avoid a GUI-only document reservation."""
        from freecad_mcp.bridge.file_review import (
            file_review_document,
            file_review_document_token,
            file_review_target,
        )
        from freecad_mcp.bridge.socket import SocketBridge

        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "false")
        registered: RegisteredTools = {}
        mcp = MagicMock()
        mcp.tool = lambda **_: (
            lambda function: registered.setdefault(function.__name__, function)
        )
        bridge = SocketBridge()
        capture = AsyncMock(
            return_value={"name": "Original", "path": "", "token": str(123)}
        )
        monkeypatch.setattr(bridge, "capture_review_document", capture)
        calls = []

        async def execute(code: str, **_kwargs: Any) -> ExecutionResult:
            calls.append(
                (
                    code,
                    file_review_target.get(),
                    file_review_document.get(),
                    file_review_document_token.get(),
                )
            )
            result = default_template if len(calls) == 1 else {"ok": True}
            return ExecutionResult(
                success=True, result=result, stdout="", stderr="", execution_time_ms=1
            )

        monkeypatch.setattr(bridge, "execute_python", execute)

        async def get_bridge() -> SocketBridge:
            return bridge

        register_cam_tools(mcp, get_bridge)
        await registered["cam_create_job"](model_objects=["Part"], doc_name=doc_name)
        assert capture.await_count == bool(default_template)
        if default_template:
            capture.assert_awaited_once_with(doc_name)
        assert calls[1][1:] == (
            (default_template, "read", "path") if default_template else None,
            "Original" if default_template else None,
            str(123) if default_template else None,
        )
        payload = _payload(calls[1][0])
        assert payload["template"] == default_template
        if default_template:
            assert payload["doc_name"] == "Original"

    async def test_no_template_cam_job_does_not_require_gui_reservation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Explicitly disabling a template remains available in headless mode."""
        from freecad_mcp.bridge.socket import SocketBridge

        registered: RegisteredTools = {}
        mcp = MagicMock()
        mcp.tool = lambda **_: (
            lambda function: registered.setdefault(function.__name__, function)
        )
        bridge = SocketBridge()
        capture = AsyncMock(side_effect=AssertionError("GUI reservation requested"))
        monkeypatch.setattr(bridge, "capture_review_document", capture)
        monkeypatch.setattr(
            bridge,
            "get_active_document",
            AsyncMock(return_value=SimpleNamespace(name="Model")),
        )
        execute = AsyncMock(
            return_value=ExecutionResult(
                success=True,
                result={"ok": True},
                stdout="",
                stderr="",
                execution_time_ms=1,
            )
        )
        monkeypatch.setattr(bridge, "execute_python", execute)

        async def get_bridge() -> SocketBridge:
            return bridge

        register_cam_tools(mcp, get_bridge)
        assert await registered["cam_create_job"](
            model_objects=["Part"], template=""
        ) == {"ok": True}
        capture.assert_not_awaited()
        assert execute.await_args is not None
        assert _payload(execute.await_args.args[0])["template"] == ""

    async def test_explicit_file_review_override_preserves_legacy_shape_dispatch(
        self,
        tools_and_bridge: tuple[RegisteredTools, AsyncMock],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        tools, bridge = tools_and_bridge
        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
        await tools["cam_add_tool_controller"](
            tool={"shape": "endmill", "parameters": {"Diameter": "4 mm"}}
        )
        bridge.execute_python.assert_awaited_once()
        payload = _payload(bridge.execute_python.await_args.args[0])
        assert payload["tool"]["shape"] == "endmill"
        assert payload["reviewed_legacy_shape"] is False

    async def test_older_bridge_without_legacy_guard_fails_closed(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        bridge.execute_python.return_value = ExecutionResult(
            success=True,
            result={"legacy": True, "path": "/tmp/custom.fcstd"},
            stdout="",
            stderr="",
            execution_time_ms=1,
        )
        with pytest.raises(ToolError, match="update the FreeCAD workbench"):
            await tools["cam_add_tool_controller"](tool={"shape": "custom"})
        assert bridge.execute_python.await_count == 1

    async def test_older_bridge_unknown_capability_gives_update_message(
        self,
        tools_and_bridge: tuple[RegisteredTools, AsyncMock],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """An older dispatcher without the guard fails closed with upgrade guidance."""
        import sys
        from types import ModuleType

        tools, bridge = tools_and_bridge
        path_module = ModuleType("Path")
        path_module.__path__ = []
        tool_module = ModuleType("Path.Tool")
        tool_module.__path__ = []
        bit_module = ModuleType("Path.Tool.Bit")
        bit_module.__dict__["findToolShape"] = lambda _name: "/tmp/custom.fcstd"
        for name, module in {
            "Path": path_module,
            "Path.Tool": tool_module,
            "Path.Tool.Bit": bit_module,
        }.items():
            monkeypatch.setitem(sys.modules, name, module)

        def old_dispatch(*_args: Any) -> None:
            raise ValueError("Unknown CAM operation: 'review_capabilities'")

        async def execute(code: str) -> ExecutionResult:
            scope = {"_robust_mcp_cam_dispatch": old_dispatch}
            exec(code, scope)  # noqa: S102
            return ExecutionResult(
                success=True,
                result=scope["_result_"],
                stdout="",
                stderr="",
                execution_time_ms=1,
            )

        bridge.execute_python.side_effect = execute
        with pytest.raises(ToolError, match="update the FreeCAD workbench"):
            await tools["cam_add_tool_controller"](tool={"shape": "custom"})

    async def test_legacy_tool_shape_with_ambiguous_backslash_fails_closed(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        bridge.execute_python.return_value = ExecutionResult(
            success=True,
            result={
                "legacy": True,
                "guard": True,
                "unsafe_path": True,
                "path": "/tmp/a\\b.fcstd",
            },
            stdout="",
            stderr="",
            execution_time_ms=1,
        )
        with pytest.raises(ToolError, match="backslash"):
            await tools["cam_add_tool_controller"](tool={"shape": "/tmp/a\\b.fcstd"})
        assert bridge.execute_python.await_count == 1

    async def test_legacy_tool_shape_unresolved_fails_closed(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        bridge.execute_python.return_value = ExecutionResult(
            success=True,
            result={"legacy": True, "guard": True, "path": None},
            stdout="",
            stderr="",
            execution_time_ms=1,
        )
        with pytest.raises(ToolError, match="ReviewUnavailable"):
            await tools["cam_add_tool_controller"](tool={"shape": "/tmp/missing.fcstd"})
        assert bridge.execute_python.await_count == 1

    async def test_add_tool_controller_uses_presets_by_default(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_add_tool_controller"](
            tool={"library_bit": "endmill_6mm"}, op_type="profile"
        )
        payload = _payload(bridge.execute_python.call_args.args[0])
        assert payload["feeds_speeds"] == "preset"
        assert payload["op_type"] == "profile"

    async def test_feeds_speeds_passes_apply(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_feeds_speeds"](tool_controllers=["TC_17"], apply=True)
        code = bridge.execute_python.call_args.args[0]
        payload = _payload(code)
        assert payload["apply"] is True
        assert payload["tool_controllers"] == ["TC_17"]
        assert _called_function(code) == "feeds_speeds"
        assert "write_result_to_tc" in _runtime_source()

    async def test_simulate_runs_in_a_transaction(
        self, tools_and_bridge: tuple[RegisteredTools, AsyncMock]
    ) -> None:
        tools, bridge = tools_and_bridge
        await tools["cam_simulate"](show_result=True, resolution=0.2)
        code = bridge.execute_python.call_args.args[0]
        assert _payload(code) == {
            "compare_with_model": True,
            "show_result": True,
            "resolution": 0.2,
        }
        assert "openTransaction" in code


def _run_like_bridge(code: str) -> None:
    """Run generated code the way the bridge does (fresh namespace)."""
    exec(compile(code, "<cam>", "exec"), {})  # noqa: S102


def _runtime_source() -> str:
    return (
        Path(__file__).resolve().parents[2]
        / "freecad/RobustMCPBridge/freecad_mcp_bridge/cam_runtime.py"
    ).read_text()


def test_old_bridge_reports_update_required() -> None:
    code = build_cam_code("capabilities", {})
    with pytest.raises(RuntimeError, match=r"update.*Bridge"):
        exec(code, {})  # noqa: S102


def _literal(name: str) -> Any:
    """A module-level literal assignment of the runtime, e.g. a registry."""
    target: ast.expr
    for node in ast.parse(_runtime_source()).body:
        if isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        else:
            continue
        if isinstance(target, ast.Name) and target.id == name:
            return ast.literal_eval(value)
    raise KeyError(name)


class TestRuntimeSource:
    """Static checks of the FreeCAD-side runtime (FreeCAD isn't importable here)."""

    def test_runtime_compiles(self) -> None:
        compile(_runtime_source(), "cam_runtime.py", "exec")

    def test_registries_reference_known_kinds(self) -> None:
        tree = ast.parse(_runtime_source())
        names = {
            t.id
            for n in tree.body
            if isinstance(n, ast.AnnAssign | ast.Assign)
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target])
            if isinstance(t, ast.Name)
        }
        assert {"OPERATIONS", "DRESSUPS", "FREECAD_BUGS"} <= names

    def test_special_operations_are_consistent(self) -> None:
        special = _literal("SPECIAL_OPERATIONS")
        assert set(special) == {"Comment", "Stop", "Copy", "Array", "SimpleCopy"}
        assert not set(special) & set(_literal("OPERATIONS"))
        for name, spec in special.items():
            assert spec["sources"] in {"none", "one", "many"}, name
            assert spec["gui"].startswith("Path.Op.Gui."), name
            # all but SimpleCopy (a Custom op) are built from a GUI-module class
            assert ("cls" in spec and "vp" in spec) or name == "SimpleCopy", name

    def test_gui_only_dressups_are_recipes(self) -> None:
        dressups = _literal("DRESSUPS")
        for name in ("Boundary2", "Mirror", "PlungeMilling"):
            assert dressups[name]["kind"] == "recipe"
            assert dressups[name]["gui"] == f"Path.Dressup.Gui.{name}"


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Load the installed runtime with a stand-in for the FreeCAD module."""
    import importlib.util
    import sys

    monkeypatch.setitem(sys.modules, "FreeCAD", MagicMock())
    path = (
        Path(__file__).resolve().parents[2]
        / "freecad/RobustMCPBridge/freecad_mcp_bridge/cam_runtime.py"
    )
    spec = importlib.util.spec_from_file_location("test_cam_runtime", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("group", ["parameters", "attributes"])
@pytest.mark.parametrize(
    ("property_name", "value"),
    [
        ("BitShape", "other.fcstd"),
        ("Proxy.obj.BitShape", "other.fcstd"),
        ("ExternalFile", "other.fcstd"),
        ("Finish", [["Matte", "Gloss"], 0]),
    ],
)
def test_reviewed_legacy_tool_rejects_file_and_nested_overrides(
    runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
    property_name: str,
    value: Any,
    group: str,
) -> None:
    import sys
    from types import ModuleType

    freecad = sys.modules["FreeCAD"]
    document = freecad.ActiveDocument
    bit = MagicMock()
    bit.BitPropertyNames = ["Diameter", "ExternalFile", "Finish"]
    bit.getTypeIdOfProperty.side_effect = lambda name: {
        "Diameter": "App::PropertyLength",
        "ExternalFile": "App::PropertyFile",
        "Finish": "App::PropertyEnumeration",
    }[name]
    factory = MagicMock()
    factory.Create.return_value = bit
    path_module = ModuleType("Path")
    path_module.__path__ = []
    tool_module = ModuleType("Path.Tool")
    tool_module.__path__ = []
    bit_module = ModuleType("Path.Tool.Bit")
    bit_module.__dict__["Factory"] = factory
    base_module = ModuleType("Path.Base")
    base_module.__path__ = []
    util_module = ModuleType("Path.Base.Util")
    set_property = MagicMock()
    util_module.__dict__["setProperty"] = set_property
    for name, module in {
        "Path": path_module,
        "Path.Tool": tool_module,
        "Path.Tool.Bit": bit_module,
        "Path.Base": base_module,
        "Path.Base.Util": util_module,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    with pytest.raises(ValueError, match="cannot be changed"):
        runtime._legacy_tool_bit(
            document,
            {"shape": "/tmp/tool.fcstd", group: {property_name: value}},
            reviewed_shape=True,
        )
    set_property.assert_not_called()
    if property_name in {"ExternalFile", "Finish"}:
        bit.Proxy.unloadBitBody.assert_called_once_with(bit)
        document.removeObject.assert_called_once_with(bit.Name)
    else:
        factory.Create.assert_not_called()


@pytest.mark.parametrize("cleanup_failure", [None, "object", "source"])
def test_reviewed_legacy_factory_failure_closes_only_new_shape_document(
    runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    cleanup_failure: str | None,
) -> None:
    """A failed factory closes its source and restores the target document."""
    import sys
    from types import ModuleType, SimpleNamespace

    freecad = sys.modules["FreeCAD"]
    existing = SimpleNamespace(Name="Existing")
    partial = SimpleNamespace(Name="PartialToolBit")
    doc = SimpleNamespace(Name="target", Objects=[existing], removeObject=MagicMock())
    if cleanup_failure == "object":
        doc.removeObject.side_effect = RuntimeError("cleanup failed")
    if cleanup_failure == "source":
        freecad.closeDocument.side_effect = RuntimeError("cleanup failed")
    freecad.__dict__["ActiveDocument"] = doc
    target = tmp_path / "shape.fcstd"
    opened = {
        "target": doc,
        "user": SimpleNamespace(FileName=str(tmp_path / "user.FCStd")),
    }
    freecad.listDocuments.side_effect = lambda: dict(opened)
    factory = MagicMock()

    def fail_create(*_args: Any) -> None:
        opened["shape"] = SimpleNamespace(FileName=str(target))
        doc.Objects.append(partial)
        raise IndexError("empty shape")

    factory.Create.side_effect = fail_create
    modules = {
        name: ModuleType(name)
        for name in (
            "Path",
            "Path.Tool",
            "Path.Tool.Bit",
            "Path.Base",
            "Path.Base.Util",
        )
    }
    for name in ("Path", "Path.Tool", "Path.Base"):
        modules[name].__path__ = []
    modules["Path.Tool.Bit"].__dict__["Factory"] = factory
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    expected_type = RuntimeError if cleanup_failure else ValueError
    expected_message = "cleanup failed" if cleanup_failure else "empty shape"
    with pytest.raises(expected_type, match=expected_message):
        runtime._legacy_tool_bit(doc, {"shape": str(target)}, reviewed_shape=True)
    freecad.closeDocument.assert_called_once_with("shape")
    freecad.setActiveDocument.assert_called_once_with("target")
    doc.removeObject.assert_called_once_with("PartialToolBit")


def test_reviewed_legacy_shape_rejects_open_source(
    runtime: Any, tmp_path: Path
) -> None:
    """Never substitute an open source document for the reviewed disk file."""
    import sys
    from types import SimpleNamespace

    freecad = sys.modules["FreeCAD"]
    shape = str(tmp_path / "shape.fcstd")
    source = SimpleNamespace(FileName=shape)
    freecad.listDocuments.return_value = {"source": source}
    document = SimpleNamespace(Objects=[])
    factory = MagicMock()
    with pytest.raises(ValueError, match="already open"):
        runtime._create_reviewed_tool_bit(document, factory, shape)
    factory.Create.assert_not_called()
    freecad.closeDocument.assert_not_called()


@pytest.mark.parametrize("failure", ["unload", "remove"])
def test_reviewed_legacy_override_cleanup_failure_propagates(
    runtime: Any, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Attempt both cleanups and abort the outer transaction if either fails."""
    import sys
    from types import ModuleType

    bit = MagicMock()
    bit.BitPropertyNames = []
    bit.Name = "ToolBit"
    if failure == "unload":
        bit.Proxy.unloadBitBody.side_effect = RuntimeError("unload failed")
    doc = MagicMock()
    if failure == "remove":
        doc.removeObject.side_effect = RuntimeError("remove failed")
    monkeypatch.setattr(runtime, "_create_reviewed_tool_bit", lambda *_: bit)
    modules = {
        name: ModuleType(name)
        for name in (
            "Path",
            "Path.Tool",
            "Path.Tool.Bit",
            "Path.Base",
            "Path.Base.Util",
        )
    }
    for name in ("Path", "Path.Tool", "Path.Base"):
        modules[name].__path__ = []
    modules["Path.Tool.Bit"].__dict__["Factory"] = MagicMock()
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    attributes = {
        "name": "test",
        "shape": "shape",
        "parameter": {"Unknown": 1},
        "attribute": {},
    }
    with pytest.raises(RuntimeError, match="cleanup failed"):
        runtime._reviewed_legacy_tool_bit(doc, attributes)
    bit.Proxy.unloadBitBody.assert_called_once_with(bit)
    doc.removeObject.assert_called_once_with("ToolBit")


@pytest.mark.parametrize(
    ("property_name", "property_type", "value"),
    [
        ("Diameter", "App::PropertyLength", "4 mm"),
        ("Finish", "App::PropertyEnumeration", "Matte"),
    ],
)
def test_reviewed_legacy_tool_allows_scalar_properties(
    runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
    property_name: str,
    property_type: str,
    value: str,
) -> None:
    import sys
    from types import ModuleType

    document = sys.modules["FreeCAD"].ActiveDocument
    bit = MagicMock()
    bit.BitPropertyNames = [property_name]
    bit.getTypeIdOfProperty.return_value = property_type
    factory = MagicMock()
    factory.Create.return_value = bit
    modules = {
        name: ModuleType(name)
        for name in (
            "Path",
            "Path.Tool",
            "Path.Tool.Bit",
            "Path.Base",
            "Path.Base.Util",
        )
    }
    for name in ("Path", "Path.Tool", "Path.Base"):
        modules[name].__path__ = []
    modules["Path.Tool.Bit"].__dict__["Factory"] = factory
    set_property = MagicMock()
    modules["Path.Base.Util"].__dict__["setProperty"] = set_property
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    assert (
        runtime._legacy_tool_bit(
            document,
            {"shape": "/tmp/tool.fcstd", "parameters": {property_name: value}},
            reviewed_shape=True,
        )
        is bit
    )
    set_property.assert_called_once_with(bit, property_name, value)


@pytest.mark.parametrize("capture_fails", [False, True])
def test_cam_report_image_view_cleanup(
    runtime: Any, monkeypatch: pytest.MonkeyPatch, capture_fails: bool
) -> None:
    """Close the prepared view once and preserve the original capture outcome."""
    from types import SimpleNamespace

    error = OSError("Scratch write failed")
    capture = MagicMock(
        return_value=b"png", side_effect=error if capture_fails else None
    )
    monkeypatch.setattr(runtime, "_capture_cam_image_bytes", capture)
    prepare_view = MagicMock(return_value=4)
    destroy_view = MagicMock()
    builder = SimpleNamespace(prepare_view=prepare_view, destroy_view=destroy_view)

    def summarize() -> bytes:
        index = builder.prepare_view("object", view="headon")
        image = builder.capture_image_to_bytes()
        builder.destroy_view(index)
        return image

    sanity = SimpleNamespace(image_builder=builder, summarize=summarize)
    if capture_fails:
        with pytest.raises(OSError, match="Scratch write failed") as exc:
            runtime._summarize_cam_report(sanity, object(), "/scratch")
        assert exc.value is error
    else:
        assert runtime._summarize_cam_report(sanity, object(), "/scratch") == b"png"
    prepare_view.assert_called_once_with("object", view="headon")
    destroy_view.assert_called_once_with(4)
    assert builder.prepare_view is prepare_view
    assert builder.destroy_view is destroy_view
    assert not hasattr(builder, "capture_image_to_bytes")


@pytest.mark.parametrize("images", [False, True])
def test_cam_report_side_files_stay_private(
    runtime: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, images: bool
) -> None:
    """The approved report path never receives the image builder's side files."""
    import sys
    import tempfile
    from types import ModuleType, SimpleNamespace

    modules = {
        name: ModuleType(name)
        for name in ("Path", "Path.Main", "Path.Main.Sanity", "Path.Main.Sanity.Sanity")
    }
    for name in ("Path", "Path.Main", "Path.Main.Sanity"):
        modules[name].__path__ = []
    builder = MagicMock()
    modules["Path.Main.Sanity"].__dict__["ImageBuilder"] = SimpleNamespace(
        ImageBuilderFactory=SimpleNamespace(get_image_builder=builder),
        DummyImageBuilder=builder,
        QtCore=object(),
    )

    class Sanity:
        filelocation: str
        image_builder: Any
        image_path: str

        def summarize(self):
            if images:
                assert self.image_builder.capture_image_to_bytes() == b"captured"
            if not images:
                assert (
                    self.image_builder.build_image(None, "base", as_bytes=True) == b""
                )
                self.image_path = self.image_builder.build_image(None, "base")
            (Path(self.filelocation) / "T1.png").write_bytes(b"temporary")
            return {
                "runData": {},
                "stockData": {"stockImage": str(Path(self.filelocation) / "T1.png")},
            }

        def get_output_report(self):
            assert (Path(self.filelocation) / "T1.png").exists()
            if not images:
                assert Path(self.image_path).read_bytes().startswith(b"\x89PNG")
            import base64

            image = (Path(self.filelocation) / "T1.png").read_bytes()
            return "data:image/png;base64," + base64.b64encode(image).decode()

    modules["Path.Main.Sanity.Sanity"].__dict__["CAMSanity"] = Sanity
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(runtime, "_doc", lambda _: MagicMock())
    monkeypatch.setattr(runtime, "_job", lambda *_: SimpleNamespace(Name="Job"))
    capture = MagicMock(return_value=b"captured")
    monkeypatch.setattr(runtime, "_capture_cam_image_bytes", capture)
    monkeypatch.setattr(
        runtime,
        "_embedded_private_scratch_directory",
        lambda prefix: tempfile.TemporaryDirectory(prefix=prefix, dir=tmp_path),
        raising=False,
    )
    report = tmp_path / "report.html"
    other = tmp_path / "T1.png"
    other.write_bytes(b"existing")
    result = runtime.check_job({"report_file": str(report), "images": images})
    assert result["report_file"] == str(report)
    assert report.read_text() == "data:image/png;base64,dGVtcG9yYXJ5"
    assert "stockImage" not in result["summary"]["stock"]
    assert other.read_bytes() == b"existing"
    assert capture.call_count == int(images)
    assert {item.name for item in tmp_path.iterdir()} == {"report.html", "T1.png"}


@pytest.mark.parametrize("mode", ["memory", "fallback", "save_failure", "read_failure"])
def test_cam_image_bytes_keep_fallback_private(
    runtime: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mode: str
) -> None:
    """A failed memory capture uses scratch and cleans even a partial image."""
    from types import SimpleNamespace

    view = MagicMock()
    buffer = MagicMock()
    buffer.open.return_value = True
    buffer.data.return_value.data.return_value = b"memory-image"
    view.grabFramebuffer.return_value.save.return_value = True
    if mode != "memory":
        view.grabFramebuffer.side_effect = RuntimeError("framebuffer unavailable")

    def save(path: str, *_args: Any) -> None:
        assert Path(path).parent == tmp_path
        if mode == "read_failure":
            return
        Path(path).write_bytes(b"fallback-image")
        if mode == "save_failure":
            raise RuntimeError("capture failed")

    view.saveImage.side_effect = save
    gui = SimpleNamespace(
        updateGui=lambda: None,
        activeDocument=lambda: SimpleNamespace(activeView=lambda: view),
    )
    monkeypatch.setattr(runtime, "FreeCADGui", gui)
    qtcore = SimpleNamespace(
        QBuffer=lambda: buffer, QIODevice=SimpleNamespace(WriteOnly=1)
    )
    if mode in {"save_failure", "read_failure"}:
        expected = RuntimeError if mode == "save_failure" else FileNotFoundError
        with pytest.raises(expected):
            runtime._capture_cam_image_bytes(qtcore, str(tmp_path))
    else:
        assert runtime._capture_cam_image_bytes(qtcore, str(tmp_path)) == (
            b"memory-image" if mode == "memory" else b"fallback-image"
        )
    assert not list(tmp_path.iterdir())
    assert view.saveImage.call_count == (0 if mode == "memory" else 1)
    view.setAnimationEnabled.assert_called_once_with(True)


def test_dispatch_rejects_incompatible_version_and_unknown_operation(
    runtime: Any,
) -> None:
    with pytest.raises(RuntimeError, match="Incompatible CAM interface"):
        runtime.dispatch(999, "capabilities", {})
    with pytest.raises(ValueError, match="Unknown CAM operation"):
        runtime.dispatch(1, "_write_output_file", {})


@pytest.mark.parametrize("server_api,direction", [(2, "older"), (0, "newer")])
def test_dispatch_reports_incompatible_bridge_direction(
    runtime: Any, server_api: int, direction: str
) -> None:
    """Mismatched components identify the older or newer bridge."""
    with pytest.raises(RuntimeError, match=direction):
        runtime.dispatch(server_api, "capabilities", {})


def test_split_output_collision_does_not_write(runtime: Any, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="duplicate output"):
        runtime._write_output_file(
            tmp_path / "job.nc", [("same", "first"), ("same", "second")], True
        )
    assert not list(tmp_path.iterdir())


def test_output_requires_explicit_overwrite(runtime: Any, tmp_path: Path) -> None:
    output = tmp_path / "job.nc"
    output.write_text("existing")
    with pytest.raises(FileExistsError, match="already exists"):
        runtime._write_output_file(output, [("", "replacement")], False)
    assert output.read_text() == "existing"
    runtime._write_output_file(output, [("", "replacement")], False, overwrite=True)
    assert output.read_text() == "replacement"


def test_invalid_operation_is_not_post_processed(runtime: Any) -> None:
    op = MagicMock(Label="Broken", Active=True, State=["Invalid"])
    job = MagicMock()
    job.Operations.Group = [op]
    with pytest.raises(ValueError, match="failed recomputation"):
        runtime._validate_post_operations(job)


def test_empty_operation_is_not_post_processed(runtime: Any) -> None:
    op = MagicMock(
        Label="Empty", Active=True, State=[], PropertiesList=["ToolController"]
    )
    op.isValid.return_value = True
    op.Path.Commands = []
    job = MagicMock()
    job.Operations.Group = [op]
    with pytest.raises(ValueError, match="no toolpath"):
        runtime._validate_post_operations(job)


@pytest.mark.parametrize("resolution", [0, -1, float("inf"), float("nan"), 1e-9])
def test_simulation_rejects_invalid_or_excessive_resolution(
    runtime: Any, resolution: float
) -> None:
    with pytest.raises(ValueError, match="resolution"):
        runtime._simulation_resolution(resolution, 60, 40)


def test_simulation_accepts_default_resolution(runtime: Any) -> None:
    assert runtime._simulation_resolution(None, 60, 40) == 0.15


def test_job_output_collision_fails_before_writing(
    runtime: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys
    from types import ModuleType, SimpleNamespace

    path_module = ModuleType("Path")
    post_module = ModuleType("Path.Post")
    utils = ModuleType("Path.Post.Utils")

    class FilenameGenerator:
        def __init__(self, **kwargs: Any) -> None:
            pass

        def generate_filenames(self) -> Any:
            while True:
                yield str(tmp_path / "same.nc")

        def set_subpartname(self, name: str) -> None:
            pass

    utils.FilenameGenerator = FilenameGenerator  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "Path", path_module)
    monkeypatch.setitem(sys.modules, "Path.Post", post_module)
    monkeypatch.setitem(sys.modules, "Path.Post.Utils", utils)
    job = SimpleNamespace(PostProcessorOutputFile="program.nc")
    with pytest.raises(ValueError, match="duplicate output"):
        runtime._write_job_output(job, [("first", "G1 X1"), ("second", "G1 X2")])
    assert not list(tmp_path.iterdir())


def test_output_rejects_symlinks(runtime: Any, tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.write_text("existing")
    link = tmp_path / "program.nc"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Creating symbolic links is unavailable on this account")
    with pytest.raises(ValueError, match="symbolic link"):
        runtime._write_output_file(link, [("", "G1")], False, overwrite=True)
    assert target.read_text() == "existing"


def test_embedded_cam_loads_without_importing_workbench(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from freecad_mcp.bridge.embedded import EmbeddedBridge

    workbench = tmp_path / "freecad/RobustMCPBridge"
    module_dir = workbench / "freecad_mcp_bridge"
    module_dir.mkdir(parents=True)
    (workbench / "__init__.py").write_text(
        "raise RuntimeError('unexpected auto-start')\n"
    )
    (module_dir / "cam_runtime.py").write_text(
        "def dispatch(version, operation, args):\n"
        "    return {'version': version, 'operation': operation, **args}\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    bridge = EmbeddedBridge()
    try:
        assert bridge._cam_dispatch(1, "capabilities", {"value": 2}) == {
            "version": 1,
            "operation": "capabilities",
            "value": 2,
        }
        from freecad_mcp.bridge.private_scratch import private_scratch_directory

        assert bridge._cam_runtime._embedded_private_scratch_directory is (
            private_scratch_directory
        )
    finally:
        bridge._executor.shutdown(wait=True)


def test_post_process_requires_active_operations(runtime: Any) -> None:
    job = MagicMock()
    job.Operations.Group = []
    with pytest.raises(ValueError, match="no active operations"):
        runtime._validate_post_operations(job)


def test_embedded_cam_finds_workbench_in_active_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Find the workbench in the profile without importing its startup code."""
    from freecad_mcp.bridge.embedded import EmbeddedBridge

    workbench = tmp_path / "Mod/RobustMCPBridge/freecad/RobustMCPBridge"
    runtime_dir = workbench / "freecad_mcp_bridge"
    runtime_dir.mkdir(parents=True)
    (workbench / "__init__.py").write_text(
        "raise RuntimeError('unexpected auto-start')\n"
    )
    (runtime_dir / "cam_runtime.py").write_text(
        "def dispatch(version, operation, args):\n    return operation\n"
    )
    monkeypatch.setattr("sys.path", [])
    bridge = EmbeddedBridge()
    bridge._fc_module = MagicMock()
    bridge._fc_module.getUserAppDataDir.return_value = str(tmp_path)
    try:
        assert bridge._cam_dispatch(1, "capabilities", {}) == "capabilities"
    finally:
        bridge._executor.shutdown(wait=True)


def test_embedded_cam_rejects_ambiguous_profile_installations(tmp_path: Path) -> None:
    """Reject multiple profile installations instead of guessing which to load."""
    from freecad_mcp.bridge.embedded import EmbeddedBridge

    for name in ("first", "second"):
        runtime = (
            tmp_path
            / f"Mod/{name}/freecad/RobustMCPBridge/freecad_mcp_bridge/cam_runtime.py"
        )
        runtime.parent.mkdir(parents=True)
        runtime.write_text("# installed runtime\n")
    bridge = EmbeddedBridge()
    bridge._fc_module = MagicMock()
    bridge._fc_module.getUserAppDataDir.return_value = str(tmp_path)
    try:
        with pytest.raises(RuntimeError, match="Multiple Robust MCP Bridge"):
            bridge._find_profile_cam_runtime()
    finally:
        bridge._executor.shutdown(wait=True)


def test_split_output_preparation_failure_leaves_no_files(
    runtime: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clean staged files when preparing a later output fails."""
    original = runtime._stage_output_file
    calls = 0

    def fail_second(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("disk full")
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime, "_stage_output_file", fail_second)
    with pytest.raises(OSError, match="disk full"):
        runtime._write_output_file(
            tmp_path / "job.nc", [("first", "G1"), ("second", "G2")], True
        )
    assert not list(tmp_path.iterdir())


def test_split_output_publication_failure_reports_published_files(
    runtime: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report earlier outputs without deleting files that may have changed."""
    original = runtime.os.link
    calls = 0

    def fail_second(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise FileExistsError("publication failed")
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime.os, "link", fail_second)
    with pytest.raises(RuntimeError, match=r"job_first\.nc"):
        runtime._write_output_file(
            tmp_path / "job.nc", [("first", "G1"), ("second", "G2")], True
        )
    assert (tmp_path / "job_first.nc").read_text() == "G1"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["job_first.nc"]


def test_output_falls_back_when_hard_links_are_unsupported(
    runtime: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exclusive creation supports filesystems that cannot create hard links."""

    def unsupported(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("hard links unsupported")

    monkeypatch.setattr(runtime.os, "link", unsupported)
    path = tmp_path / "job.nc"
    runtime._write_output_file(path, [("", "G1 X1")], False)
    assert path.read_text() == "G1 X1"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["job.nc"]


def test_output_overwrite_preserves_existing_permissions(
    runtime: Any, tmp_path: Path
) -> None:
    """Replacing a program preserves its existing access permissions."""
    import os
    import stat

    if os.name == "nt":
        pytest.skip("POSIX permission bits are unavailable on Windows")
    path = tmp_path / "job.nc"
    path.write_text("old")
    path.chmod(0o640)
    runtime._write_output_file(path, [("", "new")], False, overwrite=True)
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert path.read_text() == "new"


def test_new_output_matches_normal_file_permissions(
    runtime: Any, tmp_path: Path
) -> None:
    """New programs use the same umask-adjusted mode as ordinary files."""
    import os
    import stat

    if os.name == "nt":
        pytest.skip("POSIX permission bits are unavailable on Windows")
    baseline = tmp_path / "baseline"
    baseline.write_text("baseline")
    output = tmp_path / "job.nc"
    runtime._write_output_file(output, [("", "G1")], False)
    assert stat.S_IMODE(output.stat().st_mode) == stat.S_IMODE(baseline.stat().st_mode)


def test_atomic_rename_refuses_existing_destination(
    runtime: Any, tmp_path: Path
) -> None:
    """Atomic fallback never replaces a file created by another process."""
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source.write_text("new")
    destination.write_text("existing")
    with pytest.raises(FileExistsError):
        runtime._rename_no_replace(source, destination)
    assert source.read_text() == "new"
    assert destination.read_text() == "existing"


def test_unsupported_atomic_publication_leaves_no_output(
    runtime: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If atomic publication is unavailable no partial program is exposed."""
    import errno

    def unsupported(*_args: Any, **_kwargs: Any) -> None:
        raise OSError(errno.ENOTSUP, "unsupported")

    monkeypatch.setattr(runtime.os, "link", unsupported)
    monkeypatch.setattr(runtime, "_rename_no_replace", unsupported)
    with pytest.raises(OSError, match="cannot publish G-code atomically"):
        runtime._write_output_file(tmp_path / "job.nc", [("", "G1")], False)
    assert not list(tmp_path.iterdir())


def test_new_output_is_not_world_writable_under_permissive_umask(
    runtime: Any, tmp_path: Path
) -> None:
    """A permissive umask cannot make newly exported programs world-writable."""
    import os
    import stat

    if os.name == "nt":
        pytest.skip("POSIX permission bits are unavailable on Windows")
    old_umask = os.umask(0)
    try:
        output = tmp_path / "job.nc"
        runtime._write_output_file(output, [("", "G1")], False)
    finally:
        os.umask(old_umask)
    assert stat.S_IMODE(output.stat().st_mode) & 0o002 == 0


def test_publication_failure_does_not_delete_replaced_output(
    runtime: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file replaced by another process survives a later output failure."""
    original = runtime._publish_no_replace
    calls = 0

    def replace_then_fail(source: Any, destination: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            first = tmp_path / "job_first.nc"
            first.unlink()
            first.write_text("replacement from another process")
            raise FileExistsError("collision")
        original(source, destination)

    monkeypatch.setattr(runtime, "_publish_no_replace", replace_then_fail)
    with pytest.raises(RuntimeError, match=r"job_first\.nc"):
        runtime._write_output_file(
            tmp_path / "job.nc", [("first", "G1"), ("second", "G2")], True
        )
    assert (tmp_path / "job_first.nc").read_text() == "replacement from another process"


def test_rejects_unsafe_shared_output_directory(runtime: Any, tmp_path: Path) -> None:
    """Prevent other users from replacing staged files in shared directories."""
    import os

    if os.name == "nt":
        pytest.skip("POSIX directory permission bits are unavailable on Windows")
    tmp_path.chmod(0o777)
    try:
        with pytest.raises(PermissionError, match="not protected"):
            runtime._write_output_file(tmp_path / "job.nc", [("", "G1")], False)
    finally:
        tmp_path.chmod(0o700)
    assert not list(tmp_path.iterdir())


def test_sticky_directory_with_untrusted_owner_is_rejected(runtime: Any) -> None:
    """A sticky directory owner can replace files even when other users cannot."""
    import os
    from types import SimpleNamespace

    if os.name == "nt":
        pytest.skip("POSIX ownership is unavailable on Windows")
    directory = MagicMock()
    resolved = directory.resolve.return_value
    resolved.parents = ()
    resolved.stat.return_value = SimpleNamespace(st_mode=0o1777, st_uid=123456789)
    with pytest.raises(PermissionError, match="not protected"):
        runtime._validate_output_directory(directory)


def test_rejects_untrusted_ancestor_directory(runtime: Any, tmp_path: Path) -> None:
    """A writable ancestor can replace even a private output directory."""
    import os

    if os.name == "nt":
        pytest.skip("POSIX directory permission bits are unavailable on Windows")
    shared = tmp_path / "shared"
    output_dir = shared / "private"
    output_dir.mkdir(parents=True)
    shared.chmod(0o777)
    try:
        with pytest.raises(PermissionError, match="not protected"):
            runtime._write_output_file(output_dir / "job.nc", [("", "G1")], False)
    finally:
        shared.chmod(0o700)
    assert not list(output_dir.iterdir())


def _command(name: str, **words: float) -> SimpleNamespace:
    """Stand in for the name and numeric parameters of a FreeCAD Path.Command."""
    return SimpleNamespace(Name=name, Parameters=words)


@pytest.mark.parametrize("code", ["G02", "G03"])
@pytest.mark.parametrize("radius", [5, -5])
def test_cam_signed_radius(runtime: Any, code: str, radius: int) -> None:
    """Both directions select the short or long arc and preserve the endpoint."""
    import math

    state = runtime._MotionState(1)
    cmd = _command(code, X=6, R=radius)
    (move,) = state.moves(cmd)
    arc = move.arc
    assert (arc.sweep > 0) == (code == "G03")
    assert (abs(arc.sweep) > math.pi) == (radius < 0)
    assert list(arc.points(move.start, move.end, 0.1))[-1] == (6, 0, 1)
    assert cmd == _command(code, X=6, R=radius)


def test_cam_multiturn_helix(runtime: Any) -> None:
    """Center and endpoint modes are independent, even with a second G word."""
    import math

    state = runtime._MotionState(4)
    for cmd in (_command("G0", X=15, Y=7), _command("G90.1")):
        list(state.moves(cmd))
    (move,) = state.moves(_command("G91", G=3, I=10, J=7, P=2, Z=-6))
    assert move.arc.sweep == pytest.approx(2 * math.tau)
    points = list(move.arc.points(move.start, move.end, 100))
    assert len(points) == 8
    assert points[3] == pytest.approx((15, 7, 1))
    assert points[-1] == (15, 7, -2)
    assert dict(move.arc.extremes()) == pytest.approx({0: 5, 1: 2})
    with pytest.raises(ValueError, match="segments"):
        list(move.arc.points(move.start, move.end, 1e-12))


@pytest.mark.parametrize(
    ("cmd", "reason"),
    [
        (_command("G2", X=4, R=1), "radius"),
        (_command("G2", R=2), "full circle"),
        (_command("G2", I=1, R=1), "either"),
        (_command("G2", I=1, K=1), "outside"),
        (_command("G3", X=4, I=1), "radii"),
        (_command("G3", I=0), "nonzero"),
        (_command("G3", I=1, P=0.5), "integer"),
        (_command("G81", X=2), "no Z"),
        (_command("G81", R=1, Z=2), "above"),
        (_command("G83", R=1, Z=-1, L=10001), "integer"),
        (_command("G1", X=float("inf")), "finite"),
        (_command("G1", A=30), "three-axis"),
        (_command("G20"), "Unsupported"),
    ],
)
def test_cam_invalid_motion(runtime: Any, cmd: SimpleNamespace, reason: str) -> None:
    """Bad geometry fails simulation and leaves an inspectable path with a warning."""
    state = runtime._MotionState(5)
    with pytest.raises(ValueError, match=reason):
        list(state.moves(cmd))
    op = SimpleNamespace(
        Path=SimpleNamespace(Commands=[_command("G1", Z=0, F=1), cmd]),
        PropertiesList=[],
    )
    summary = runtime.path_summary(op)
    assert summary["commands"] == 2
    assert "cut_bound_box" not in summary
    assert reason in summary["warnings"][0]


def test_cam_drilling_traverse_and_cancel(runtime: Any) -> None:
    """Traverse at clearance, switch retract modes mid-series and cancel with G80."""
    state = runtime._MotionState(5)
    list(state.moves(_command("G99")))
    first = list(state.moves(_command("G81", X=5, Z=-4, R=-1)))
    assert first[0].end == (5, 0, 5)
    assert first[-1].end == (5, 0, -1)
    list(state.moves(_command("G98")))
    second = list(state.moves(_command("X10", R=2)))
    assert second[0].end == (5, 0, 2)
    assert second[-2].end == (10, 0, -4)
    assert second[-1].end == (10, 0, 5)
    list(state.moves(_command("G80")))
    with pytest.raises(ValueError, match="without an active"):
        list(state.moves(_command("X15")))


def test_cam_summary_modal_moves(runtime: Any) -> None:
    """Rapid feeds, dwell words and inactive operations do not alter the cut."""

    def operation(*commands: Any, active: bool = True) -> SimpleNamespace:
        return SimpleNamespace(
            Path=SimpleNamespace(Commands=commands), Active=active, PropertiesList=[]
        )

    first = operation(_command("G00", X=10, Y=4, Z=3, F=15), _command("G1", Z=-1, F=2))
    skipped = operation(_command("G1", X=500, F=99), active=False)
    last = operation(_command("G04", X=15), _command("X20"), _command("G0", Z=5, X=25))
    job = SimpleNamespace(
        Operations=SimpleNamespace(Group=[first, skipped, last]), Stock=None
    )
    summary = runtime.path_summary(last, job)
    assert summary["cut_bound_box"] == [10, 20, 4, 4, -1, -1]
    assert summary["feeds_mm_per_min"] == [120]
    assert summary["by_command"] == {"G04": 1, "X20": 1, "G0": 1}


@pytest.mark.parametrize(
    "resolution", [0, -1, float("nan"), float("inf"), 1e-320, 0.001]
)
def test_cam_simulation_grid_limits(runtime: Any, resolution: float) -> None:
    """Reject unreasonable grids before handing dimensions to native code."""
    with pytest.raises(ValueError, match="resolution"):
        runtime._simulation_resolution(resolution, 5000, 0.00001)


def test_cam_volumes(runtime: Any) -> None:
    """The uncut voxel baseline differs from the stock volume even without a cut."""
    for remaining, expected in ((110, 0), (105, 5), (111, 0), (0, 100)):
        volumes = runtime._simulation_volumes(100.0, 110.0, remaining)
        assert volumes["removed_volume"] == expected
        assert volumes["remaining_volume"] == 100 - expected
    with pytest.raises(ValueError, match="volume"):
        runtime._simulation_volumes(100.0, 0, 0)


@pytest.mark.parametrize(
    ("mode", "r1", "r2", "expected"), [("G91", -3, -4, -4), ("G90", 2, 1, -5)]
)
def test_cam_sticky_depth_with_new_retract_plane(
    runtime: Any, mode: str, r1: float, r2: float, expected: float
) -> None:
    """A sticky incremental Z tracks R while an absolute depth stays fixed."""
    state = runtime._MotionState(5)
    for cmd in (_command(mode), _command("G99"), _command("G81", X=10, Z=-5, R=r1)):
        list(state.moves(cmd))
    second = list(state.moves(_command("G81", X=10, R=r2)))
    assert second[-2].end[2] == expected
    assert second[-1].end[2] == 1


def test_cam_prior_error_attribution(runtime: Any) -> None:
    """Job inspection and single path replay both identify the original error."""
    broken = SimpleNamespace(
        Label="Broken arc",
        Path=SimpleNamespace(Commands=[_command("G2", R=2)]),
        PropertiesList=[],
    )
    later = SimpleNamespace(
        Label="Later cut",
        Path=SimpleNamespace(Commands=[_command("G1", X=2)]),
        PropertiesList=[],
    )
    job = SimpleNamespace(Operations=SimpleNamespace(Group=[broken, later]), Stock=None)
    state = runtime._MotionState()
    runtime.path_summary(broken, job, state=state)
    for shared in (state, None):
        path = runtime.path_summary(later, job, state=shared)
        assert "Broken arc" in path["warnings"][0]
        assert "cut_bound_box" not in path


def test_cam_sticky_radius_word_after_distance_mode_change(runtime: Any) -> None:
    """Omitting the programmed R and Z is equivalent to repeating both words."""
    state = runtime._MotionState(5)
    for cmd in (
        _command("G99"),
        _command("G81", X=10, Y=8, Z=-7, R=-5),
        _command("G91"),
    ):
        list(state.moves(cmd))
    second = list(state.moves(_command("G81", X=10)))
    assert second[-2].end == (20, 8, -7)
    assert second[-1].end == (20, 8, 0)
    list(state.moves(_command("G90")))
    third = list(state.moves(_command("G81", X=30)))
    assert third[-2].end == (30, 8, -7)
    assert third[-1].end == (30, 8, -5)


def test_cam_arc_expansion_error_labels_operation(
    runtime: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even deferred segment budget failures name the offending path."""
    import sys

    monkeypatch.setitem(sys.modules, "Path", MagicMock())
    op = SimpleNamespace(
        Label="Long helix",
        Path=SimpleNamespace(Commands=[_command("G3", I=1, P=25000)]),
    )
    with pytest.raises(ValueError, match="Long helix: Arc needs too many segments"):
        runtime._sim_apply(MagicMock(), None, runtime._MotionState(0), op, 0.1, 0)
