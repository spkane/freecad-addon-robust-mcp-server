"""Utility functions for FreeCAD MCP tools.

This module provides shared utilities for tool implementations,
including transaction wrapping for undo support.
"""

import textwrap

from freecad_mcp.bridge.transactions import TRANSACTION_PROGRAM


def wrap_with_transaction(
    code: str,
    transaction_name: str,
    doc_expr: str = "FreeCAD.ActiveDocument",
) -> str:
    """Wrap Python code with FreeCAD transaction for undo support.

    FreeCADCmd needs temporary undo recording for rollback. The GUI CAM
    factory manages its own nested transactions, so keep its existing
    document transaction behavior.

    Args:
        code: The Python code to wrap. Should set `_result_` for return value.
        transaction_name: Human-readable name for the transaction (shown in undo menu).
        doc_expr: Expression to get the document. Defaults to "FreeCAD.ActiveDocument".

    Returns:
        Code string wrapped with transaction open/commit/abort handling.

    Example:
        >>> code = '''
        ... box = doc.addObject("Part::Box", "MyBox")
        ... box.Length = 10
        ... _result_ = {"name": box.Name}
        ... '''
        >>> wrapped = wrap_with_transaction(code, "Create Box")
    """
    indented_code = textwrap.indent(code.strip(), "    ")

    return (
        TRANSACTION_PROGRAM
        + f"""
@contextmanager
def _cam_transaction(doc: Any, title: str) -> Iterator[None]:
    if doc is None:
        yield
    elif not FreeCAD.GuiUp:
        with _transaction(doc, title):
            yield
    else:
        # Path.Main.Gui.Job.Create opens and closes its own transaction.
        doc.openTransaction(title)
        try:
            yield
            doc.commitTransaction()
        except Exception:
            doc.abortTransaction()
            raise

_txn_doc = {doc_expr}
with _cam_transaction(_txn_doc, {transaction_name!r}):
{indented_code}
"""
    )
