"""Check that the authenticated FreeCAD bridge reports an active GUI."""

from tests.integration.auth_support import integration_proxy

# Run inside FreeCAD. Use the loaded package so the probe shares its registry
# and does not depend on the workbench directory being on sys.path.
LOADED_BRIDGE = """
import sys
for prefix in ("_robust_mcp_bridge_standalone.", "freecad.RobustMCPBridge.freecad_mcp_bridge.",
               "freecad_mcp_bridge.", ""):
    bridge_server = sys.modules.get(prefix + "server")
    bridge_utils = sys.modules.get(prefix + "bridge_utils")
    if bridge_server is not None and bridge_utils is not None:
        running_bridge = bridge_utils.get_running_plugin()
        if running_bridge is not None:
            bridge_server = sys.modules[type(running_bridge).__module__]
            break
else:
    raise RuntimeError("The running bridge could not be identified")
"""


def gui_is_ready() -> bool:
    """Return true only for a successful execution reporting an active GUI."""
    result = integration_proxy().execute("_result_ = bool(FreeCAD.GuiUp)")
    return (
        isinstance(result, dict)
        and result.get("success") is True
        and result.get("result") is True
    )


if __name__ == "__main__":
    raise SystemExit(0 if gui_is_ready() else 1)
