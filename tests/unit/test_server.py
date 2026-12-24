"""Tests for the main server module."""

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from freecad_mcp.config import FreecadMode

# Default argv for main() tests to avoid argparse errors
DEFAULT_ARGV: list[str] = ["freecad-mcp"]


class TestDefaultPortOverrides:
    """Port overrides follow the effective connection mode."""

    def test_cli_port_targets_default_socket(self) -> None:
        from freecad_mcp.server import apply_cli_args_to_env

        args = MagicMock(
            mode=None,
            transport=None,
            host=None,
            port=12345,
            http_port=None,
            log_level=None,
        )
        with patch.dict(os.environ, {}, clear=True):
            apply_cli_args_to_env(args)
            assert os.environ["FREECAD_SOCKET_PORT"] == "12345"
            assert "FREECAD_XMLRPC_PORT" not in os.environ

    def test_cli_port_replaces_invalid_environment_port(self) -> None:
        from freecad_mcp.server import apply_cli_args_to_env

        args = MagicMock(
            mode=None,
            transport=None,
            host=None,
            port=12345,
            http_port=None,
            log_level=None,
        )
        with patch.dict(os.environ, {"FREECAD_SOCKET_PORT": "99999"}, clear=True):
            apply_cli_args_to_env(args)
            assert os.environ["FREECAD_SOCKET_PORT"] == "12345"

    def test_cli_port_handles_case_insensitive_environment(self) -> None:
        from freecad_mcp.config import ServerConfig
        from freecad_mcp.server import apply_cli_args_to_env

        args = MagicMock(
            mode=None,
            transport=None,
            host=None,
            port=12345,
            http_port=None,
            log_level=None,
        )
        with patch.dict(
            os.environ,
            {"freecad_mode": "xmlrpc", "freecad_xmlrpc_port": "99999"},
            clear=True,
        ):
            apply_cli_args_to_env(args)
            config = ServerConfig()
            assert config.mode == FreecadMode.XMLRPC
            assert config.xmlrpc_port == 12345

    def test_explicit_cli_mode_overrides_case_variant(self) -> None:
        from freecad_mcp.config import ServerConfig
        from freecad_mcp.server import apply_cli_args_to_env

        args = MagicMock(
            mode="socket",
            transport=None,
            host=None,
            port=12345,
            http_port=None,
            log_level=None,
        )
        with patch.dict(os.environ, {"freecad_mode": "xmlrpc"}, clear=True):
            apply_cli_args_to_env(args)
            config = ServerConfig()
            assert config.mode == FreecadMode.SOCKET
            assert config.socket_port == 12345

    def test_cli_port_respects_explicit_xmlrpc(self) -> None:
        from freecad_mcp.server import apply_cli_args_to_env

        args = MagicMock(
            mode="xmlrpc",
            transport=None,
            host=None,
            port=12345,
            http_port=None,
            log_level=None,
        )
        with patch.dict(os.environ, {}, clear=True):
            apply_cli_args_to_env(args)
            assert os.environ["FREECAD_XMLRPC_PORT"] == "12345"
            assert "FREECAD_SOCKET_PORT" not in os.environ

    @pytest.mark.asyncio
    async def test_check_port_targets_default_socket(self) -> None:
        import freecad_mcp.server as server_module

        bridge = AsyncMock()
        bridge.get_freecad_version.return_value = {"version": "test"}
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(
                server_module,
                "credentials_from_config",
                return_value=("paired", MagicMock()),
            ),
            patch(
                "freecad_mcp.bridge.socket.SocketBridge", return_value=bridge
            ) as socket,
        ):
            assert await server_module.check_freecad_connection(port=12345)
            assert socket.call_args.kwargs["port"] == 12345
            assert "FREECAD_XMLRPC_PORT" not in os.environ

    @pytest.mark.asyncio
    async def test_check_port_replaces_invalid_environment_port(self) -> None:
        import freecad_mcp.server as server_module

        bridge = AsyncMock()
        bridge.get_freecad_version.return_value = {"version": "test"}
        with (
            patch.dict(os.environ, {"FREECAD_SOCKET_PORT": "99999"}, clear=True),
            patch.object(
                server_module,
                "credentials_from_config",
                return_value=("paired", MagicMock()),
            ),
            patch(
                "freecad_mcp.bridge.socket.SocketBridge", return_value=bridge
            ) as socket,
        ):
            assert await server_module.check_freecad_connection(port=12345)
            assert socket.call_args.kwargs["port"] == 12345

    @pytest.mark.asyncio
    async def test_check_port_uses_case_insensitive_xmlrpc_mode(self) -> None:
        import freecad_mcp.server as server_module

        bridge = AsyncMock()
        bridge.get_freecad_version.return_value = {"version": "test"}
        with (
            patch.dict(
                os.environ,
                {"freecad_mode": "xmlrpc", "freecad_xmlrpc_port": "99999"},
                clear=True,
            ),
            patch.object(
                server_module,
                "credentials_from_config",
                return_value=("paired", MagicMock()),
            ),
            patch(
                "freecad_mcp.bridge.xmlrpc.XmlRpcBridge", return_value=bridge
            ) as xmlrpc,
        ):
            assert await server_module.check_freecad_connection(port=12345)
            assert xmlrpc.call_args.kwargs["port"] == 12345


class TestGetInstanceId:
    """Tests for get_instance_id function."""

    def test_returns_string(self):
        """Instance ID should be a string."""
        from freecad_mcp.server import get_instance_id

        instance_id = get_instance_id()
        assert isinstance(instance_id, str)

    def test_returns_uuid_format(self):
        """Instance ID should be a valid UUID format."""
        from freecad_mcp.server import get_instance_id

        instance_id = get_instance_id()
        # UUID format: 8-4-4-4-12 hex characters
        parts = instance_id.split("-")
        assert len(parts) == 5
        assert len(parts[0]) == 8
        assert len(parts[1]) == 4
        assert len(parts[2]) == 4
        assert len(parts[3]) == 4
        assert len(parts[4]) == 12

    def test_consistent_across_calls(self):
        """Instance ID should be consistent within a process."""
        from freecad_mcp.server import get_instance_id

        id1 = get_instance_id()
        id2 = get_instance_id()
        assert id1 == id2


class TestGetPackageVersion:
    """Tests for package version metadata."""

    def test_returns_distribution_version(self) -> None:
        """Installed distribution metadata should supply the server version."""
        import freecad_mcp.server as server_module

        with patch.object(server_module, "distribution_version", return_value="0.7.0"):
            assert server_module.get_package_version() == "0.7.0"

    def test_returns_source_fallback_without_metadata(self) -> None:
        """A source checkout without metadata should still report a version."""
        import freecad_mcp.server as server_module

        with patch.object(
            server_module,
            "distribution_version",
            side_effect=server_module.PackageNotFoundError,
        ):
            assert server_module.get_package_version() == "0.0.0.dev0+unknown"


class TestGetBridge:
    """Tests for get_bridge function."""

    @pytest.mark.asyncio
    async def test_raises_when_not_initialized(self):
        """Should raise RuntimeError when bridge is not initialized."""
        import freecad_mcp.server as server_module

        # Save original bridge
        original_bridge = server_module._bridge

        try:
            # Set bridge to None
            server_module._bridge = None

            with pytest.raises(RuntimeError, match="not initialized"):
                await server_module.get_bridge()
        finally:
            # Restore original bridge
            server_module._bridge = original_bridge

    @pytest.mark.asyncio
    async def test_returns_bridge_when_initialized(self):
        """Should return bridge when it's initialized."""
        import freecad_mcp.server as server_module

        # Save original bridge
        original_bridge = server_module._bridge

        try:
            # Set up mock bridge
            mock_bridge = MagicMock()
            server_module._bridge = mock_bridge

            bridge = await server_module.get_bridge()
            assert bridge is mock_bridge
        finally:
            # Restore original bridge
            server_module._bridge = original_bridge


class TestLifespan:
    """Tests for the lifespan context manager."""

    @pytest.mark.asyncio
    async def test_unconfigured_startup_uses_socket(self) -> None:
        """Default startup uses the real configuration and never selects embedded."""
        import freecad_mcp.server as server_module

        bridge = AsyncMock()
        bridge.get_freecad_version.return_value = {"version": "1.0"}
        signer = MagicMock()
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(
                server_module,
                "credentials_from_config",
                return_value=("paired", signer),
            ),
            patch(
                "freecad_mcp.bridge.socket.SocketBridge", return_value=bridge
            ) as socket,
            patch("freecad_mcp.bridge.embedded.EmbeddedBridge") as embedded,
        ):
            async with server_module.lifespan(MagicMock()):
                socket.assert_called_once_with(
                    host="localhost",
                    port=9876,
                    execution_timeout_ms=30000,
                    client_id="paired",
                    signer=signer,
                )
                embedded.assert_not_called()
                bridge.connect.assert_awaited_once()
            bridge.disconnect.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_default_startup_fails_without_pairing(self) -> None:
        """An unpaired default startup fails instead of falling back to embedded."""
        import freecad_mcp.server as server_module

        with (
            patch.dict(os.environ, {}, clear=True),
            patch(
                "freecad_mcp.bridge.credential_store.read_credential",
                side_effect=FileNotFoundError,
            ),
            patch("freecad_mcp.bridge.xmlrpc.XmlRpcBridge") as xmlrpc,
            patch("freecad_mcp.bridge.embedded.EmbeddedBridge") as embedded,
            pytest.raises(FileNotFoundError),
        ):
            async with server_module.lifespan(MagicMock()):
                pytest.fail("Unpaired startup must fail")
        xmlrpc.assert_not_called()
        embedded.assert_not_called()

    @pytest.mark.asyncio
    async def test_embedded_mode_initialization(self):
        """Should initialize embedded bridge in embedded mode."""
        import freecad_mcp.server as server_module

        mock_config = MagicMock()
        mock_config.mode = FreecadMode.EMBEDDED
        mock_config.freecad_path = None
        mock_config.timeout_ms = 45000

        mock_embedded_bridge = AsyncMock()
        mock_embedded_bridge.get_freecad_version = AsyncMock(
            return_value={"version": "1.0.0", "gui_available": False}
        )

        with (
            patch.object(server_module, "get_config", return_value=mock_config),
            patch(
                "freecad_mcp.bridge.embedded.EmbeddedBridge",
                return_value=mock_embedded_bridge,
            ) as mock_embedded_class,
        ):
            mock_server = MagicMock()

            async with server_module.lifespan(mock_server):
                # Bridge should be initialized
                mock_embedded_class.assert_called_once_with(
                    freecad_path=None,
                    execution_timeout_ms=45000,
                )
                mock_embedded_bridge.connect.assert_called_once()

            # After exiting, disconnect should be called
            mock_embedded_bridge.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_xmlrpc_mode_initialization(self):
        """Should initialize XML-RPC bridge in xmlrpc mode."""
        import freecad_mcp.server as server_module

        mock_config = MagicMock()
        mock_config.mode = FreecadMode.XMLRPC
        mock_config.socket_host = "localhost"
        mock_config.xmlrpc_port = 9875
        mock_config.timeout_ms = 45000
        signer = MagicMock()

        mock_xmlrpc_bridge = AsyncMock()
        mock_xmlrpc_bridge.get_freecad_version = AsyncMock(
            return_value={"version": "1.0.0", "gui_available": True}
        )

        with (
            patch.object(server_module, "get_config", return_value=mock_config),
            patch.object(
                server_module,
                "credentials_from_config",
                return_value=("paired", signer),
            ),
            patch(
                "freecad_mcp.bridge.xmlrpc.XmlRpcBridge",
                return_value=mock_xmlrpc_bridge,
            ) as mock_xmlrpc_class,
        ):
            mock_server = MagicMock()

            async with server_module.lifespan(mock_server):
                mock_xmlrpc_class.assert_called_once_with(
                    host="localhost",
                    port=9875,
                    execution_timeout_ms=45000,
                    client_id="paired",
                    signer=signer,
                )
                mock_xmlrpc_bridge.connect.assert_called_once()

            mock_xmlrpc_bridge.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_socket_mode_initialization(self):
        """Should initialize socket bridge in socket mode."""
        import freecad_mcp.server as server_module

        mock_config = MagicMock()
        mock_config.mode = FreecadMode.SOCKET
        mock_config.socket_host = "localhost"
        mock_config.socket_port = 9876
        mock_config.timeout_ms = 45000

        signer = MagicMock()

        mock_socket_bridge = AsyncMock()
        mock_socket_bridge.get_freecad_version = AsyncMock(
            return_value={"version": "1.0.0", "gui_available": True}
        )

        with (
            patch.object(server_module, "get_config", return_value=mock_config),
            patch.object(
                server_module,
                "credentials_from_config",
                return_value=("paired", signer),
            ),
            patch(
                "freecad_mcp.bridge.socket.SocketBridge",
                return_value=mock_socket_bridge,
            ) as mock_socket_class,
        ):
            mock_server = MagicMock()

            async with server_module.lifespan(mock_server):
                mock_socket_class.assert_called_once_with(
                    host="localhost",
                    port=9876,
                    execution_timeout_ms=45000,
                    client_id="paired",
                    signer=signer,
                )
                mock_socket_bridge.connect.assert_called_once()

            mock_socket_bridge.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_version_fetch_failure_logs_warning(self):
        """Should log warning if version fetch fails."""
        import freecad_mcp.server as server_module

        mock_config = MagicMock()
        mock_config.mode = FreecadMode.EMBEDDED
        mock_config.freecad_path = None
        mock_config.timeout_ms = 30000

        mock_bridge = AsyncMock()
        mock_bridge.get_freecad_version = AsyncMock(
            side_effect=Exception("Connection failed")
        )

        with (
            patch.object(server_module, "get_config", return_value=mock_config),
            patch(
                "freecad_mcp.bridge.embedded.EmbeddedBridge",
                return_value=mock_bridge,
            ),
            patch.object(server_module.logger, "warning") as mock_warning,
        ):
            mock_server = MagicMock()

            async with server_module.lifespan(mock_server):
                # Warning should be logged
                mock_warning.assert_called_once()
                assert "Could not get FreeCAD version" in str(mock_warning.call_args)


class TestRegisterAllComponents:
    """Tests for register_all_components function."""

    def test_registers_tools(self) -> None:
        """Should register all tool categories."""
        from freecad_mcp.server import mcp

        # The function is called at module load, but we can verify
        # that the mcp instance exists and has tools registered
        assert mcp is not None
        assert mcp.name == "freecad-mcp"
        assert mcp.version

    @pytest.mark.asyncio
    @pytest.mark.timeout(3)
    async def test_first_tool_call_completes(self) -> None:
        """The first registered tool call should complete without hanging."""
        import freecad_mcp.server as server_module

        original_bridge = server_module._bridge
        mock_bridge = AsyncMock()
        mock_bridge.get_freecad_version.return_value = {
            "version": "1.0.2",
            "gui_available": True,
        }

        try:
            server_module._bridge = mock_bridge
            result = await server_module.mcp.call_tool("get_freecad_version", {})

            assert result is not None
            mock_bridge.get_freecad_version.assert_awaited_once_with()
        finally:
            server_module._bridge = original_bridge


class TestMain:
    """Tests for main function."""

    def test_main_prints_instance_id(self) -> None:
        """Main should print instance ID on startup when FREECAD_MCP_TESTING is set."""
        import freecad_mcp.server as server_module
        from freecad_mcp.config import TransportType

        mock_config = MagicMock()
        mock_config.log_level = "INFO"
        mock_config.mode = FreecadMode.EMBEDDED
        mock_config.transport = TransportType.STDIO

        with (
            patch.object(sys, "argv", DEFAULT_ARGV),
            patch.object(server_module, "get_config", return_value=mock_config),
            patch.object(server_module.mcp, "run") as mock_run,
            patch("builtins.print") as mock_print,
            patch.dict(os.environ, {"FREECAD_MCP_TESTING": "1"}),
        ):
            # Mock run to exit immediately
            mock_run.return_value = None

            server_module.main()

            # Check that instance ID was printed to stderr (not stdout, to avoid
            # corrupting JSON-RPC in stdio mode)
            print_calls = [str(call) for call in mock_print.call_args_list]
            assert any("FREECAD_MCP_INSTANCE_ID=" in call for call in print_calls)
            # Verify it was printed to stderr
            instance_id_call = next(
                call
                for call in mock_print.call_args_list
                if "FREECAD_MCP_INSTANCE_ID=" in str(call)
            )
            assert instance_id_call.kwargs.get("file") == sys.stderr

    def test_main_prints_package_version(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The version command should report the installed distribution."""
        import freecad_mcp.server as server_module

        with (
            patch.object(sys, "argv", ["freecad-mcp", "--version"]),
            patch.object(server_module, "get_package_version", return_value="0.7.0"),
            pytest.raises(SystemExit) as exit_info,
        ):
            server_module.main()

        assert exit_info.value.code == 0
        assert "freecad-mcp 0.7.0" in capsys.readouterr().out

    def test_main_no_instance_id_without_testing_env(self):
        """Main should NOT print instance ID when FREECAD_MCP_TESTING is unset."""
        import freecad_mcp.server as server_module
        from freecad_mcp.config import TransportType

        mock_config = MagicMock()
        mock_config.log_level = "INFO"
        mock_config.mode = FreecadMode.EMBEDDED
        mock_config.transport = TransportType.STDIO

        # Ensure FREECAD_MCP_TESTING is not set
        env_without_testing = {
            k: v for k, v in os.environ.items() if k != "FREECAD_MCP_TESTING"
        }

        with (
            patch.object(sys, "argv", DEFAULT_ARGV),
            patch.object(server_module, "get_config", return_value=mock_config),
            patch.object(server_module.mcp, "run") as mock_run,
            patch("builtins.print") as mock_print,
            patch.dict(os.environ, env_without_testing, clear=True),
        ):
            # Mock run to exit immediately
            mock_run.return_value = None

            server_module.main()

            # Check that instance ID was NOT printed
            print_calls = [str(call) for call in mock_print.call_args_list]
            assert not any("FREECAD_MCP_INSTANCE_ID=" in call for call in print_calls)

    def test_main_http_transport(self) -> None:
        """Main should start HTTP transport when configured."""
        import freecad_mcp.server as server_module
        from freecad_mcp.config import TransportType

        mock_config = MagicMock()
        mock_config.log_level = "INFO"
        mock_config.mode = FreecadMode.EMBEDDED
        mock_config.transport = TransportType.HTTP
        mock_config.http_host = "127.0.0.1"
        mock_config.http_port = 8080
        mock_config.http_allowed_hosts = ["127.0.0.1:*"]
        mock_config.http_allowed_origins = ["http://127.0.0.1:*"]
        mock_config.http_api_key.get_secret_value.return_value = "a" * 40

        with (
            patch.object(sys, "argv", DEFAULT_ARGV),
            patch.object(server_module, "get_config", return_value=mock_config),
            patch.object(server_module.mcp, "streamable_http_app") as mock_app,
            patch("uvicorn.run") as mock_run,
            patch("builtins.print"),
        ):
            server_module.main()

            mock_run.assert_called_once()
            call_kwargs = mock_run.call_args.kwargs
            assert call_kwargs.get("host") == "127.0.0.1"
            assert call_kwargs.get("port") == 8080
            security = mock_app.call_args.kwargs.get("transport_security")
            assert security is not None
            assert security.enable_dns_rebinding_protection is True
            assert security.allowed_hosts == ["127.0.0.1:*"]
            assert security.allowed_origins == ["http://127.0.0.1:*"]

    def test_main_http_requires_api_key(self) -> None:
        """HTTP startup must fail before creating an unprotected listener."""
        import freecad_mcp.server as server_module
        from freecad_mcp.config import TransportType

        config = MagicMock()
        config.log_level = "INFO"
        config.mode = FreecadMode.EMBEDDED
        config.transport = TransportType.HTTP
        config.http_api_key = None
        with (
            patch.object(sys, "argv", DEFAULT_ARGV),
            patch.object(server_module, "get_config", return_value=config),
            patch("uvicorn.run") as run,
            pytest.raises(RuntimeError, match="FREECAD_HTTP_API_KEY"),
        ):
            server_module.main()
        run.assert_not_called()

    def test_main_stdio_transport(self):
        """Main should start stdio transport by default."""
        import freecad_mcp.server as server_module
        from freecad_mcp.config import TransportType

        mock_config = MagicMock()
        mock_config.log_level = "INFO"
        mock_config.mode = FreecadMode.EMBEDDED
        mock_config.transport = TransportType.STDIO

        with (
            patch.object(sys, "argv", DEFAULT_ARGV),
            patch.object(server_module, "get_config", return_value=mock_config),
            patch.object(server_module.mcp, "run") as mock_run,
            patch("builtins.print"),
        ):
            server_module.main()

            # Should call run without transport arguments (stdio is default)
            mock_run.assert_called_once_with()


class TestStdioProtocolCleanliness:
    """Tests to ensure stdio mode produces clean JSON-RPC output.

    These tests verify that stdout contains ONLY valid JSON-RPC messages,
    with no debug output, print statements, or other text that would corrupt
    the MCP protocol. This is critical for compatibility with MCP clients
    like Claude Desktop.

    The bug this catches: Any print() to stdout (instead of stderr) will
    cause MCP clients to fail with JSON parse errors like:
        "Unexpected token 'F', "FREECAD_MC"... is not valid JSON"
    """

    def test_no_stdout_before_jsonrpc(self):
        """Verify no stray output appears on stdout before JSON-RPC messages.

        This test spawns the MCP server as a subprocess and validates that
        ALL stdout output is valid JSON-RPC. Any non-JSON output on stdout
        will corrupt the MCP protocol.
        """
        import json
        import os
        import subprocess
        import time

        # Start the MCP server process
        # Use a non-existent FreeCAD host so it won't actually connect
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "freecad_mcp.server",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={
                **dict(os.environ),
                "FREECAD_MODE": "xmlrpc",
                "FREECAD_XMLRPC_PORT": "59999",  # Non-existent port
                "FREECAD_SOCKET_HOST": "localhost",
            },
        )

        try:
            # Ensure pipes are available
            assert proc.stdin is not None
            assert proc.stdout is not None

            # Send a minimal MCP initialize request
            init_request = {
                "jsonrpc": "2.0",
                "id": 0,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0.0"},
                },
            }
            request_bytes = json.dumps(init_request).encode() + b"\n"
            proc.stdin.write(request_bytes)
            proc.stdin.flush()

            # Give the server a moment to respond
            time.sleep(0.5)

            # Set stdout to non-blocking mode
            os.set_blocking(proc.stdout.fileno(), False)

            # Read any available stdout
            stdout_data = b""
            try:
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    stdout_data += chunk
            except (BlockingIOError, TypeError):
                pass  # No more data available

            # Validate that ALL stdout is valid JSON-RPC
            # Each line should be a valid JSON object
            stdout_text = stdout_data.decode("utf-8", errors="replace")
            lines = [line.strip() for line in stdout_text.split("\n") if line.strip()]

            for line in lines:
                try:
                    parsed = json.loads(line)
                    # Should be a JSON-RPC message (has jsonrpc field)
                    assert "jsonrpc" in parsed, (
                        f"stdout contains JSON but not JSON-RPC: {line[:100]}"
                    )
                except json.JSONDecodeError as e:
                    pytest.fail(
                        f"stdout contains non-JSON output which corrupts MCP protocol!\n"
                        f"Invalid line: {line[:200]!r}\n"
                        f"JSON error: {e}\n\n"
                        f"All stdout lines:\n{stdout_text[:1000]}"
                    )

        finally:
            # Clean up the process
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()

    def test_instance_id_on_stderr_not_stdout(self) -> None:
        """Verify FREECAD_MCP_INSTANCE_ID is printed to stderr, not stdout.

        The instance ID must go to stderr because stdout is reserved for
        JSON-RPC messages in stdio mode.
        """
        import os
        import subprocess
        import time

        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "freecad_mcp.server",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={
                **dict(os.environ),
                "FREECAD_MODE": "xmlrpc",
                "FREECAD_XMLRPC_PORT": "59999",
                "FREECAD_SOCKET_HOST": "localhost",
                "FREECAD_MCP_TESTING": "1",  # Enable stderr instance ID output
            },
        )

        try:
            # Ensure pipes are available
            assert proc.stdout is not None
            assert proc.stderr is not None

            # Set pipes to non-blocking mode
            os.set_blocking(proc.stdout.fileno(), False)
            os.set_blocking(proc.stderr.fileno(), False)

            # Poll for stderr content with timeout (CI systems can be slower)
            stderr_data = b""
            max_wait = 5.0  # 5 second timeout
            poll_interval = 0.1
            elapsed = 0.0

            while elapsed < max_wait:
                try:
                    chunk = proc.stderr.read(4096)
                    if chunk:
                        stderr_data += chunk
                        # Check if we got the instance ID
                        if b"FREECAD_MCP_INSTANCE_ID=" in stderr_data:
                            break
                except (BlockingIOError, TypeError):
                    pass  # No data available yet

                time.sleep(poll_interval)
                elapsed += poll_interval

            stderr_text = stderr_data.decode("utf-8", errors="replace")

            # Instance ID should be in stderr
            assert "FREECAD_MCP_INSTANCE_ID=" in stderr_text, (
                f"Instance ID not found in stderr after {max_wait}s.\n"
                f"stderr: {stderr_text[:500]}"
            )

            # Read stdout (should NOT contain instance ID)
            stdout_data = b""
            try:
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    stdout_data += chunk
            except (BlockingIOError, TypeError):
                pass  # No more data available

            stdout_text = stdout_data.decode("utf-8", errors="replace")

            # Instance ID should NOT be in stdout
            assert "FREECAD_MCP_INSTANCE_ID=" not in stdout_text, (
                f"Instance ID incorrectly appears in stdout, corrupting MCP protocol!\n"
                f"stdout: {stdout_text[:500]}"
            )

        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


class TestToolErrorReasons:
    """Clients receive the reason of a tool failure, not only the tool name."""

    @staticmethod
    async def _call(error: Exception) -> tuple[bool, str]:
        """Call a tool that raises an error, through the MCP protocol."""
        from mcp import Client
        from mcp_types import TextContent

        from freecad_mcp.server import FreecadMCPServer

        server = FreecadMCPServer("test")

        @server.tool()
        async def pad() -> str:
            raise error

        async with Client(server) as client:
            result = await client.call_tool("pad", {})
        content = result.content[0]
        assert isinstance(content, TextContent)
        return bool(result.is_error), content.text

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("error", "reason"),
        [
            (ValueError("Sketch not found: 'Base'"), "Sketch not found: 'Base'"),
            (RuntimeError("FreeCAD bridge not initialized"), "not initialized"),
            (ConnectionError("refused"), "refused"),
            (TimeoutError(), "TimeoutError"),
        ],
    )
    async def test_client_receives_the_reason(self, error, reason) -> None:
        """The text of an exception, or at least its type, reaches the client."""
        is_error, text = await self._call(error)
        assert is_error
        assert reason in text

    @pytest.mark.asyncio
    async def test_tool_error_is_not_repeated(self) -> None:
        """A tool can still raise ToolError with its own message."""
        from mcp.server.mcpserver.exceptions import ToolError

        _, text = await self._call(ToolError("ReviewDenied"))
        assert text.count("ReviewDenied") == 1

    @pytest.mark.asyncio
    async def test_traceback_stays_in_the_server_log(self, caplog) -> None:
        """The server logs the traceback, which the client does not receive."""
        _, text = await self._call(ValueError("reason"))
        assert "Traceback" not in text
        record = next(r for r in caplog.records if r.name == "freecad_mcp.server")
        assert record.exc_info is not None

    @pytest.mark.asyncio
    async def test_sync_tools_and_schemas_are_preserved(self) -> None:
        """The registered tool keeps its description, arguments, and result."""
        from mcp import Client

        from freecad_mcp.server import FreecadMCPServer

        server = FreecadMCPServer("test")

        @server.tool()
        def double(value: int) -> int:
            """Double a value."""
            return value * 2

        async with Client(server) as client:
            (tool,) = (await client.list_tools()).tools
            result = await client.call_tool("double", {"value": 4})
        assert tool.name == "double"
        assert tool.description == "Double a value."
        assert tool.input_schema["properties"]["value"]["type"] == "integer"
        assert result.structured_content == {"result": 8}

    def test_the_server_reports_reasons(self) -> None:
        """The FreeCAD tools are registered in this type of server."""
        import freecad_mcp.server as server_module

        assert isinstance(server_module.mcp, server_module.FreecadMCPServer)
