"""Protocol-level regression tests for the MCP server."""

import asyncio
import importlib
import json
import os
import secrets
import socket
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import httpx2
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from freecad_mcp.resources.workflows import WORKFLOWS
from freecad_mcp.tools.operations import OPERATION_META

if TYPE_CHECKING:
    from mcp_types import RequestParamsMeta

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEST_SERVER = PROJECT_ROOT / "tests" / "fixtures" / "authenticated_mcp_server.py"
HTTP_TEST_KEY = "test-only-key-0123456789abcdef0123456789"


def _execute_freecad_code(code: str) -> dict[str, Any]:
    """Return minimal FreeCAD-compatible results for bridge calls."""
    result: Any = True
    if "FreeCAD.Version" in code:
        result = {
            "version": "1.0.2",
            "version_tuple": [1, 0, 2],
            "build_date": "test",
            "python_version": sys.version,
            "gui_available": False,
        }
    return {
        "success": True,
        "result": result,
        "stdout": "",
        "stderr": "",
    }


@contextmanager
def _fake_xmlrpc_server() -> Iterator[int]:
    """Run a minimal local XML-RPC bridge and yield its assigned port."""
    addon_dir = str(PROJECT_ROOT / "freecad" / "RobustMCPBridge")
    sys.path.insert(0, addon_dir)
    try:
        auth_module = importlib.import_module("freecad_mcp_bridge.authentication")
        server_module = importlib.import_module("freecad_mcp_bridge.server")
    finally:
        sys.path.remove(addon_dir)
    verifier = auth_module.create_hmac_verifier({"test-client": b"\x01" * 32}.get)
    plugin = server_module.FreecadMCPPlugin(
        host="127.0.0.1",
        xmlrpc_port=0,
        authenticator=auth_module.BridgeAuthenticator(verifier),
    )
    plugin._execute_via_queue = lambda code, _timeout, _dispatch=None: (
        _execute_freecad_code(code)
    )
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server, daemon=True)
    thread.start()

    try:
        deadline = time.monotonic() + 5
        while plugin._xmlrpc_server is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._xmlrpc_server is not None
        yield plugin._xmlrpc_server.server_address[1]
    finally:
        plugin._running = False
        thread.join(timeout=3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


def _server_environment(xmlrpc_port: int) -> dict[str, str]:
    """Build the environment for an MCP server using the fake bridge."""
    return {
        **{k: v for k, v in os.environ.items() if k.upper() != "FREECAD_TOOL_PROFILES"},
        "FREECAD_MODE": "xmlrpc",
        "FREECAD_SOCKET_HOST": "127.0.0.1",
        "FREECAD_XMLRPC_PORT": str(xmlrpc_port),
        "FREECAD_TRANSPORT": "stdio",
        "FREECAD_BRIDGE_CLIENT_ID": "test-client",
        "FREECAD_BRIDGE_SECRET": "01" * 32,
    }


def _available_tcp_port() -> int:
    """Ask the operating system for a currently available loopback port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        return cast("int", port_socket.getsockname()[1])


async def _stop_process(process: asyncio.subprocess.Process) -> None:
    """Stop a protocol-test server process without leaving a child behind."""
    if process.returncode is not None:
        await process.wait()
        return

    process.terminate()
    try:
        await asyncio.wait_for(process.wait(), timeout=2)
    except TimeoutError:
        process.kill()
        await process.wait()


async def _start_streamable_http_server(
    xmlrpc_port: int,
) -> tuple[asyncio.subprocess.Process, int]:
    """Start the HTTP test server, retrying an early port-bind failure."""
    attempts = 3
    return_codes: list[int] = []

    for _ in range(attempts):
        http_port = _available_tcp_port()
        environment = {
            **_server_environment(xmlrpc_port),
            "FREECAD_TRANSPORT": "http",
            "FREECAD_HTTP_HOST": "127.0.0.1",
            "FREECAD_HTTP_PORT": str(http_port),
            "FREECAD_HTTP_API_KEY": HTTP_TEST_KEY,
            "FREECAD_HTTP_ALLOWED_HOSTS": '["127.0.0.1:*"]',
            "FREECAD_HTTP_ALLOWED_ORIGINS": '["http://127.0.0.1:*"]',
        }
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            str(TEST_SERVER),
            env=environment,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

        for _ in range(50):
            if process.returncode is not None:
                return_codes.append(process.returncode)
                await process.wait()
                break
            try:
                with socket.create_connection(("127.0.0.1", http_port), timeout=0.1):
                    return process, http_port
            except OSError:
                await asyncio.sleep(0.1)
        else:
            await _stop_process(process)
            pytest.fail("Streamable HTTP server did not start")

    raise AssertionError(
        "Streamable HTTP server exited before readiness after "
        f"{attempts} port-allocation attempts (return codes: {return_codes})"
    )


@pytest.mark.asyncio
@pytest.mark.timeout(10)
@pytest.mark.parametrize("unsafe", [False, True])
async def test_stdio_first_tool_call_completes(unsafe: bool) -> None:
    """Initialize, list tools, and complete a first call over MCP stdio."""
    with _fake_xmlrpc_server() as xmlrpc_port:
        server_parameters = StdioServerParameters(
            command=sys.executable,
            args=[str(TEST_SERVER)],
            env={
                **_server_environment(xmlrpc_port),
                "FREECAD_ALLOW_UNSAFE_CODE": str(unsafe),
            },
        )
        with tempfile.TemporaryFile(mode="w+") as stderr:
            async with stdio_client(server_parameters, errlog=stderr) as streams:
                async with ClientSession(*streams) as session:
                    initialize_result = await session.initialize()
                    tools_result = await session.list_tools()
                    call_result = await session.call_tool("get_freecad_version")

        assert initialize_result.server_info.name == "freecad-mcp"
        assert initialize_result.server_info.version
        instructions = initialize_result.instructions
        assert instructions and len(instructions) < 650
        assert "PartDesign" in instructions and "doc_name" in instructions
        assert "stop on denial" in instructions
        assert "get_operation_status" in instructions
        assert "execute_python" not in instructions
        initial = instructions + tools_result.model_dump_json()
        for guide in WORKFLOWS.values():
            assert all(guidance not in initial for _, guidance in guide)
        assert any(tool.name == "get_freecad_version" for tool in tools_result.tools)
        names = {tool.name for tool in tools_result.tools}
        file_tools = {
            "open_document",
            "save_document",
            "export_step",
            "export_stl",
            "export_3mf",
            "export_obj",
            "export_iges",
            "import_step",
            "import_stl",
            "spreadsheet_import_csv",
            "spreadsheet_export_csv",
            "insert_part_from_library",
            "draft_shapestring",
            "draft_text_on_surface",
            "cam_post_process",
            "cam_create_job",
            "cam_add_tool_controller",
            "cam_export_job_template",
            "cam_check_job",
            "cam_simulate",
            "cam_import_tool_library",
            "cam_export_tool_library",
            "read_macro",
            "delete_macro",
        }
        assert file_tools <= names
        for name in file_tools:
            tool = next(t for t in tools_result.tools if t.name == name)
            assert tool.annotations is not None
            assert tool.annotations.open_world_hint is True
            assert tool.annotations.read_only_hint is (name == "read_macro")
            assert tool.annotations.destructive_hint is (name != "read_macro")
        assert {
            "execute_python",
            "safe_execute",
            "run_macro",
            "create_macro",
            "create_macro_from_template",
        }.issubset(names) is unsafe
        if not unsafe:
            assert not names.intersection(
                {
                    "execute_python",
                    "safe_execute",
                    "run_macro",
                    "create_macro",
                    "create_macro_from_template",
                }
            )
        else:
            unsafe_tools = {
                "execute_python",
                "safe_execute",
                "run_macro",
                "create_macro",
                "create_macro_from_template",
            }
            for tool in tools_result.tools:
                if tool.name in unsafe_tools:
                    assert tool.annotations is not None
                    assert tool.annotations.read_only_hint is False
                    assert tool.annotations.destructive_hint is True
                    assert tool.annotations.idempotent_hint is False
                    assert tool.annotations.open_world_hint is True
            execute = next(t for t in tools_result.tools if t.name == "execute_python")
            assert "code" in execute.input_schema["properties"]
            assert execute.description is not None
            assert "full permissions" in execute.description
        assert call_result.is_error is False


@pytest.mark.asyncio
@pytest.mark.timeout(10)
async def test_streamable_http_first_tool_call_completes() -> None:
    """Initialize, list tools, and complete a first call over Streamable HTTP."""
    with _fake_xmlrpc_server() as xmlrpc_port:
        process, http_port = await _start_streamable_http_server(xmlrpc_port)

        try:
            for _ in range(50):
                try:
                    with socket.create_connection(
                        ("127.0.0.1", http_port), timeout=0.1
                    ):
                        break
                except OSError:
                    await asyncio.sleep(0.1)
            else:
                pytest.fail("Streamable HTTP server did not start")

            async with httpx2.AsyncClient() as http:
                url = f"http://127.0.0.1:{http_port}/mcp"
                assert (await http.post(url)).status_code == 401
                http.headers["Authorization"] = f"Bearer {HTTP_TEST_KEY}"
                for headers, status in (
                    ({"Host": "example.invalid"}, 421),
                    ({"Origin": "https://example.invalid"}, 403),
                ):
                    response = await http.post(url, headers=headers, json={})
                    assert response.status_code == status
                http.headers["Origin"] = f"http://127.0.0.1:{http_port}"
                async with streamable_http_client(url, http_client=http) as streams:
                    async with ClientSession(*streams[:2]) as session:
                        initialize_result = await session.initialize()
                        tools_result = await session.list_tools()
                        call_result = await session.call_tool("get_freecad_version")

            assert initialize_result.server_info.name == "freecad-mcp"
            assert any(
                tool.name == "get_freecad_version" for tool in tools_result.tools
            )
            assert call_result.is_error is False
        finally:
            await _stop_process(process)


@pytest.mark.asyncio
@pytest.mark.timeout(20)
async def test_http_operation_ownership() -> None:
    """A shared HTTP API key and FreeCAD pairing grant no operation access."""
    with _fake_xmlrpc_server() as port:
        process, http_port = await _start_streamable_http_server(port)
        try:
            url = f"http://127.0.0.1:{http_port}/mcp"
            headers = {"Authorization": f"Bearer {HTTP_TEST_KEY}"}
            async with httpx2.AsyncClient(headers=headers) as http:
                async with streamable_http_client(url, http_client=http) as streams:
                    async with ClientSession(*streams[:2]) as session:
                        await session.initialize()
                        assert (
                            await session.call_tool("get_operation_status")
                        ).is_error
                        key = secrets.token_hex(32)
                        http.headers["X-FreeCAD-Operation-Key"] = key
                        params = {
                            "tool_name": "get_freecad_version",
                            "retain_result": True,
                        }
                        for invalid in (
                            {"queue_timeout_ms": 999},
                            {"wait_timeout_ms": 600001},
                        ):
                            denied = await session.call_tool(
                                "prepare_operation", {**params, **invalid}
                            )
                            assert denied.is_error
                        reserve = await session.call_tool(
                            "prepare_operation",
                            {
                                **params,
                                "queue_timeout_ms": 1000,
                                "wait_timeout_ms": 600000,
                            },
                        )
                        assert not reserve.is_error, reserve
                        op = reserve.structured_content["operation_id"]
                        meta = cast("RequestParamsMeta", {OPERATION_META: op})
                        args = {"operation_id": op}
                        http.headers["X-FreeCAD-Operation-Key"] = secrets.token_hex(32)
                        for action in ("get_operation_status", "cancel_operation"):
                            denied = await session.call_tool(action, args)
                            assert denied.structured_content == {
                                **args,
                                "state": "unknown",
                            }
                        assert (
                            await session.call_tool("get_freecad_version", meta=meta)
                        ).is_error
                        http.headers["X-FreeCAD-Operation-Key"] = key
                        replies = await asyncio.gather(
                            *(
                                session.call_tool("get_freecad_version", meta=meta)
                                for _ in range(2)
                            )
                        )
                        assert sum(reply.is_error for reply in replies) == 1
                        ok = next(reply for reply in replies if not reply.is_error)
                        assert ok.meta and ok.meta[OPERATION_META] == op
                        status = await session.call_tool("get_operation_status", args)
                        assert status.structured_content["state"] == "succeeded"
                        assert key not in repr(status)
                        first = await session.call_tool(
                            "get_operation_result", {**args, "limit": 8}
                        )
                        assert first.structured_content["next_offset"] == 8
                        page = await session.call_tool(
                            "get_operation_result", {**args, "offset": 8}
                        )
                        assert (
                            page.structured_content["complete"]
                            and not page.structured_content["truncated"]
                        )
                        assert (
                            json.loads(
                                first.structured_content["data"]
                                + page.structured_content["data"]
                            )
                            == ok.structured_content
                        )
                        http.headers["X-FreeCAD-Operation-Key"] = secrets.token_hex(32)
                        foreign = await session.call_tool("get_operation_result", args)
                        assert foreign.structured_content == {"available": False}
        finally:
            await _stop_process(process)


@pytest.mark.asyncio
@pytest.mark.timeout(15)
async def test_stdio_profiles() -> None:
    """Apply startup settings to the real stdio registry and discovery summary."""
    with _fake_xmlrpc_server() as port:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(TEST_SERVER)],
            env={
                **_server_environment(port),
                "FREECAD_TOOL_PROFILES": " printing, printing ",
                "FREECAD_ALLOW_UNSAFE_CODE": "true",
            },
        )
        with tempfile.TemporaryFile(mode="w+") as stderr:
            async with stdio_client(params, errlog=stderr) as streams:
                async with ClientSession(*streams) as session:
                    init = await session.initialize()
                    tools = await session.list_tools()
                    summary = await session.read_resource("freecad://discovery")
                    uris = {
                        str(r.uri) for r in (await session.list_resources()).resources
                    }
                    for prompt_name in ("freecad_startup", "freecad_guidance"):
                        prompt = await session.get_prompt(prompt_name)
                        guidance = getattr(prompt.messages[0].content, "text", "")
                        for uri in ("freecad://status", "freecad://active-document"):
                            assert uri in uris and uri in guidance
                        assert "get_connection_status()" not in guidance
                        assert "tools/list" in guidance
                    denied = await session.call_tool("execute_python", {})
    assert "get_operation_status" not in (init.instructions or "")
    assert {tool.name for tool in tools.tools} == {
        "import_stl",
        "export_stl",
        "export_3mf",
    }
    assert json.loads(getattr(summary.contents[0], "text", ""))["profiles"] == [
        "printing"
    ]
    assert denied.is_error
