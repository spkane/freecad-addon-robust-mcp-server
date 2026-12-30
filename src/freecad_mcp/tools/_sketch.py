"""Build FreeCAD-side sketch and datum attachment checks for one transaction."""

from freecad_mcp.bridge.transactions import TRANSACTION_PROGRAM

_ATTACHMENT = r"""
import re

_V = FreeCAD.Vector
_z = _V(0, 0, 1)
_roles = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}

def _plane(doc, body, ref):
    if body is not None and ref in _roles.values():
        matches = [obj for obj in body.Origin.OriginFeatures
                   if obj.TypeId == "App::Plane" and getattr(obj, "Role", None) == ref]
    else:
        obj = doc.getObject(ref)
        matches = [obj] if obj is not None else doc.getObjectsByLabel(ref)
    if not matches:
        raise ValueError("Plane not found: " + repr(ref))
    if len(matches) != 1:
        raise ValueError("Plane reference is ambiguous. Use an internal name: " + repr(ref))
    plane = matches[0]
    if plane.TypeId not in ("App::Plane", "PartDesign::Plane", "Part::DatumPlane"):
        raise ValueError("Expected an origin or datum plane: " + repr(ref))
    if plane.getParentGeoFeatureGroup() != body:
        raise ValueError("Plane must belong to the target body or share the standalone sketch's scope")
    return plane

def _face(body, ref):
    if body is None or body.Tip is None:
        raise ValueError("Face support requires a body with a tip")
    # A link to the Body itself introduces a cycle and can apply its
    # placement twice. The tip shape already includes its feature placement.
    tip = body.Tip
    faces = tip.Shape.Faces
    index = int(ref[4:]) - 1
    if not 0 <= index < len(faces):
        raise ValueError("Face not found on body tip: " + ref)
    face = faces[index]
    # A planar face may have a B-spline surface after import or conversion.
    if face.findPlane() is None:
        raise ValueError("Sketch support must be a planar face: " + ref)
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
    # FlatFace projects the feature origin onto the supporting plane.
    base = tip.Placement.Base
    point = base + normal * normal.dot(face.CenterOfMass - base)
    frame = body.getGlobalPlacement()
    return tip, frame.multVec(point), frame.Rotation.multVec(normal)

def _create(doc, body, ref, name, offset, check_owner):
    datum = offset is not None
    ref = _roles.get(ref, ref)
    support = None
    sub = ""
    rotation = None
    if body is None and ref in _roles.values():
        rotation = {
            "XY_Plane": FreeCAD.Rotation(),
            "XZ_Plane": FreeCAD.Rotation(_V(1, 0, 0), 90),
            "YZ_Plane": FreeCAD.Rotation(_V(0, 1, 0), 90),
        }[ref]
        expected_base = _V(0, 0, 0)
        expected_normal = rotation.multVec(_z)
    elif not datum and re.fullmatch("Face[1-9][0-9]*", ref):
        support, expected_base, expected_normal = _face(body, ref)
        sub = ref
    else:
        support = _plane(doc, body, ref)
        frame = support.getGlobalPlacement()
        expected_normal = frame.Rotation.multVec(_z)
        expected_base = frame.Base + expected_normal * (offset or 0.0)

    kind = "PartDesign::Plane" if datum else "Sketcher::SketchObject"
    obj = body.newObject(kind, name) if body is not None else doc.addObject(kind, name)
    check_owner()
    prop = "AttachmentSupport" if hasattr(obj, "AttachmentSupport") else "Support"
    if support is None:
        obj.Placement = FreeCAD.Placement(expected_base, rotation)
    else:
        setattr(obj, prop, [(support, sub)] if prop == "AttachmentSupport" else (support, [sub]))
        obj.MapMode = "FlatFace"
        if datum:
            obj.AttachmentOffset = FreeCAD.Placement(_z * offset, FreeCAD.Rotation())
    check_owner()
    if doc.recompute() is False:
        raise ValueError("Attachment recompute failed")
    check_owner()
    if obj.getParentGeoFeatureGroup() != body:
        raise ValueError("Feature was created outside its requested scope")
    return _verify(obj, prop, support, sub, expected_base, expected_normal)

def _verify(obj, prop, support, sub, expected_base, expected_normal):
    if {"Invalid", "Error", "Touched"} & set(obj.State):
        raise ValueError("Attachment recompute failed: " + obj.getStatusString())
    links = getattr(obj, prop)
    attached = None
    if support is None:
        if links or obj.MapMode != "Deactivated":
            raise ValueError("Unexpected support on standalone sketch")
    else:
        if isinstance(links, tuple):
            links = [links]
        valid_subs = {(sub,)} if sub else {(), ("",)}
        if (obj.MapMode != "FlatFace" or not links or len(links) != 1
                or links[0][0] != support or tuple(links[0][1]) not in valid_subs):
            raise ValueError("FreeCAD did not retain the requested support")
        attached = {"name": support.Name, "label": support.Label,
                    "type_id": support.TypeId, "sub_element": sub or None}
        if {"Invalid", "Error", "Touched"} & set(support.State):
            raise ValueError("Invalid sketch support: " + support.Name)
    pose = obj.getGlobalPlacement()
    normal = pose.Rotation.multVec(_z)
    if not (pose.Base.distanceToPoint(expected_base) <= 1e-7
            and normal.distanceToPoint(expected_normal) <= 1e-7):
        raise ValueError("Sketch or datum origin or normal differs from the requested support")
    return {"name": obj.Name, "label": obj.Label, "type_id": obj.TypeId,
            "support": str(getattr(obj, prop)), "attached_to": attached,
            "map_mode": obj.MapMode, "origin": list(pose.Base), "normal": list(normal)}

def _attach(doc_name, body_name, ref, name, offset):
    if not ref.strip():
        raise ValueError("Specify a sketch support plane")
    doc = FreeCAD.ActiveDocument if doc_name is None else FreeCAD.getDocument(doc_name)
    if doc is None:
        if doc_name is not None or body_name is not None or ref not in (*_roles, *_roles.values()):
            raise ValueError("No document found for the requested support")
        if _busy():
            raise RuntimeError("Finish the active FreeCAD transaction before editing")
        doc = FreeCAD.newDocument("Unnamed")
    body = None
    if body_name is not None:
        body = doc.getObject(body_name)
        if body is None or body.TypeId != "PartDesign::Body":
            raise ValueError("Body not found: " + repr(body_name))
    if offset is not None and body is None:
        raise ValueError("Datum plane requires a body")
    title = "Create Sketch" if offset is None else "Create Datum Plane"
    with _transaction(doc, title) as check_owner:
        if doc.recompute() is False:
            raise ValueError("Could not recompute sketch support")
        check_owner()
        return _create(doc, body, ref, name, offset, check_owner)
"""


def build_attachment_code(
    doc_name: str | None,
    body_name: str | None,
    plane: str,
    name: str | None,
    offset: float | None = None,
) -> str:
    """Create a sketch, or a datum plane when a numeric offset is supplied."""
    target = name or ("Sketch" if offset is None else "DatumPlane")
    return (
        TRANSACTION_PROGRAM
        + _ATTACHMENT
        + f"\n_result_ = _attach({doc_name!r}, {body_name!r}, {plane!r}, {target!r}, {offset!r})\n"
    )
