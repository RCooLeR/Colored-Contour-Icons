import io
import zipfile

import pytest
from PIL import Image

from colored_contour_icons.build import build_atlas
from colored_contour_icons.client import ClientData
from colored_contour_icons.render import ToneRamp, recolor_contour


@pytest.mark.parametrize("mode", ["RGB", "RGBA", "P"])
def test_client_png_recolour_preserves_transparency(tmp_path, mode):
    source = Image.new(mode, (4, 1))
    if mode == "P":
        source.putpalette([0, 0, 0, 80, 80, 80, 160, 160, 160, 255, 255, 255])
        source.putdata([0, 1, 2, 3])
        source.info["transparency"] = bytes([0, 31, 127, 255])
    elif mode == "RGBA":
        source.putdata([(0, 0, 0, 0), (80, 80, 80, 31),
                        (160, 160, 160, 127), (255, 255, 255, 255)])
    else:
        source.putdata([(0, 0, 0), (80, 80, 80), (160, 160, 160), (255, 255, 255)])
    encoded = io.BytesIO()
    source.save(encoded, format="PNG")
    packages = tmp_path / "res" / "packages"
    packages.mkdir(parents=True)
    name = "ussr-R01_IS"
    with zipfile.ZipFile(packages / "gui-part1.pkg", "w") as archive:
        archive.writestr("gui/maps/icons/vehicle/contour/" + name + ".png", encoded.getvalue())

    client = ClientData(tmp_path)
    loaded = client.contour_image(name)
    result = recolor_contour(loaded, ToneRamp((10, 20, 30), (80, 100, 120), (220, 230, 240)))
    output = io.BytesIO()
    result.save(output, format="PNG", optimize=True, compress_level=9)
    output.seek(0)
    with Image.open(output) as decoded:
        assert decoded.format == "PNG"
        assert decoded.mode == "RGBA"
        assert decoded.size == source.size
        assert decoded.getchannel("A").tobytes() == source.convert("RGBA").getchannel("A").tobytes()
        assert decoded.getpixel((3, 0)) == (220, 230, 240, 255)
        assert decoded.getpixel((1, 0))[:3] != loaded.getpixel((1, 0))[:3]
        if mode != "RGB":
            assert decoded.getpixel((0, 0)) == (0, 0, 0, 0)


def test_dxt5_atlas_replaces_contour_and_preserves_other_blocks(tmp_path):
    atlas = Image.new("RGBA", (8, 8), (0, 0, 255, 255))
    encoded = io.BytesIO()
    atlas.save(encoded, format="DDS", pixel_format="DXT5")
    original_dds = encoded.getvalue()
    name = "ussr-R01_IS"
    xml = ("<TextureAtlas><SubTexture><name>%s</name><x>0</x><y>0</y>"
           "<width>4</width><height>4</height></SubTexture></TextureAtlas>" % name).encode()
    packages = tmp_path / "res" / "packages"
    packages.mkdir(parents=True)
    with zipfile.ZipFile(packages / "gui-part1.pkg", "w") as archive:
        archive.writestr("gui/flash/atlases/battleAtlas.xml", xml)
        archive.writestr("gui/flash/atlases/battleAtlas.dds", original_dds)
    contours = tmp_path / "contours"
    contours.mkdir()
    Image.new("RGBA", (4, 4), (255, 0, 0, 255)).save(contours / (name + ".png"))
    output = tmp_path / "atlas"

    result = build_atlas(ClientData(tmp_path), "battleAtlas", contours, {name: "heavyTank"}, output)

    patched = (output / "battleAtlas.dds").read_bytes()
    assert (output / "battleAtlas.xml").read_bytes() == xml
    assert result["size"] == [8, 8]
    assert result["entriesReplaced"] == 1
    assert result["blocksPatched"] == 1
    assert result["blocksPreserved"] == 3
    assert patched[:128] == original_dds[:128]
    assert patched[128:144] != original_dds[128:144]
    assert patched[144:] == original_dds[144:]
    with Image.open(io.BytesIO(patched)) as decoded:
        assert decoded.size == (8, 8)
        assert decoded.convert("RGBA").getpixel((1, 1)) == (255, 0, 0, 255)
        assert decoded.convert("RGBA").getpixel((5, 5)) == (0, 0, 255, 255)
