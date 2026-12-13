"""Preserve a colour test's shared part coordinates and project extruder IDs."""

from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET


def write(folder, parts):
    model = ET.Element(
        "model",
        unit="millimeter",
        xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
        **{"xml:lang": "en-US"},
    )
    ET.SubElement(model, "metadata", name="Application").text = "3D Print Max"
    resources = ET.SubElement(model, "resources")
    cfg = ET.Element("config")
    obj = ET.SubElement(cfg, "object", id="3")
    ET.SubElement(obj, "metadata", key="name", value="Coverage trial")
    ET.SubElement(obj, "metadata", key="extruder", value="1")
    for i, (key, m) in enumerate(parts.items(), 1):
        part = ET.SubElement(obj, "part", id=str(i), subtype="normal_part")
        ET.SubElement(part, "metadata", key="name", value=key)
        ET.SubElement(part, "metadata", key="extruder", value=str(i))
        solid = ET.SubElement(resources, "object", id=str(i), type="model", name=key)
        mesh = ET.SubElement(solid, "mesh")
        verts = ET.SubElement(mesh, "vertices")
        tris = ET.SubElement(mesh, "triangles")
        for v in m.vertices:
            ET.SubElement(verts, "vertex", **{k: f"{x:.7f}" for k, x in zip("xyz", v)})
        for f in m.faces:
            ET.SubElement(tris, "triangle", **{"v" + str(n + 1): str(x) for n, x in enumerate(f)})
    group = ET.SubElement(resources, "object", id="3", type="model", name="Coverage trial")
    components = ET.SubElement(group, "components")
    for i in ("1", "2"):
        ET.SubElement(components, "component", objectid=i)
    ET.SubElement(ET.SubElement(model, "build"), "item", objectid="3", transform="1 0 0 0 1 0 0 0 1 10 10 0")
    with ZipFile(folder / "colour.3mf", "x", ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="application/xml"/></Types>',
        )
        z.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" Target="/3D/3dmodel.model"/></Relationships>',
        )
        for path, data in [("3D/3dmodel.model", model), ("Metadata/model_settings.config", cfg)]:
            z.writestr(path, ET.tostring(data, encoding="utf-8", xml_declaration=True))
