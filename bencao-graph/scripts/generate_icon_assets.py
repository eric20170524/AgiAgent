from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


OUT_DIR = Path(__file__).resolve().parents[1] / "assets" / "icons"
BASE_SIZE = 1024


def rounded_rect(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def make_gradient(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = img.load()
    for y in range(size):
        for x in range(size):
            nx = x / max(size - 1, 1)
            ny = y / max(size - 1, 1)
            t = (nx * 0.42 + ny * 0.58)
            r = int(18 + (33 - 18) * t)
            g = int(122 + (154 - 122) * t)
            b = int(120 + (108 - 120) * t)
            px[x, y] = (r, g, b, 255)
    return img


def generate_icon(size: int = BASE_SIZE) -> Image.Image:
    scale = size / BASE_SIZE
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg = make_gradient(size)

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle(
        [int(72 * scale), int(72 * scale), int(952 * scale), int(952 * scale)],
        radius=int(210 * scale),
        fill=255,
    )
    canvas.alpha_composite(Image.composite(bg, Image.new("RGBA", (size, size), (0, 0, 0, 0)), mask))

    draw = ImageDraw.Draw(canvas)

    # Soft inner highlight.
    rounded_rect(
        draw,
        [int(118 * scale), int(108 * scale), int(906 * scale), int(910 * scale)],
        int(170 * scale),
        fill=(255, 255, 255, 18),
        outline=(255, 255, 255, 38),
        width=max(1, int(5 * scale)),
    )

    # Evidence document.
    doc_shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(doc_shadow)
    rounded_rect(
        shadow_draw,
        [int(284 * scale), int(210 * scale), int(752 * scale), int(810 * scale)],
        int(52 * scale),
        fill=(0, 40, 38, 90),
    )
    doc_shadow = doc_shadow.filter(ImageFilter.GaussianBlur(int(18 * scale)))
    canvas.alpha_composite(doc_shadow)

    rounded_rect(
        draw,
        [int(260 * scale), int(184 * scale), int(728 * scale), int(784 * scale)],
        int(52 * scale),
        fill=(244, 250, 248, 255),
        outline=(215, 232, 225, 255),
        width=max(1, int(6 * scale)),
    )

    # Folded page corner.
    draw.polygon(
        [
            (int(612 * scale), int(184 * scale)),
            (int(728 * scale), int(300 * scale)),
            (int(612 * scale), int(300 * scale)),
        ],
        fill=(223, 239, 234, 255),
    )
    draw.line(
        [(int(612 * scale), int(184 * scale)), (int(612 * scale), int(300 * scale)), (int(728 * scale), int(300 * scale))],
        fill=(198, 221, 214, 255),
        width=max(1, int(5 * scale)),
    )

    # Evidence check lines.
    for idx, y in enumerate([388, 466, 544]):
        color = (28, 115, 111, 255) if idx == 0 else (67, 102, 99, 235)
        draw.rounded_rectangle(
            [int(365 * scale), int(y * scale), int(640 * scale), int((y + 26) * scale)],
            radius=int(13 * scale),
            fill=color,
        )
        draw.ellipse(
            [int(317 * scale), int((y - 2) * scale), int(347 * scale), int((y + 28) * scale)],
            fill=(229, 184, 74, 255),
        )

    # Medical evidence cross.
    cross_color = (224, 80, 78, 255)
    draw.rounded_rectangle(
        [int(455 * scale), int(630 * scale), int(533 * scale), int(720 * scale)],
        radius=int(20 * scale),
        fill=cross_color,
    )
    draw.rounded_rectangle(
        [int(449 * scale), int(636 * scale), int(539 * scale), int(714 * scale)],
        radius=int(20 * scale),
        fill=cross_color,
    )

    # Local knowledge graph nodes.
    node_color = (229, 184, 74, 255)
    edge_color = (31, 92, 90, 210)
    nodes = [(235, 670), (180, 540), (235, 410)]
    for a, b in zip(nodes, nodes[1:]):
        draw.line(
            [(int(a[0] * scale), int(a[1] * scale)), (int(b[0] * scale), int(b[1] * scale))],
            fill=edge_color,
            width=max(1, int(10 * scale)),
        )
    for x, y in nodes:
        draw.ellipse(
            [int((x - 34) * scale), int((y - 34) * scale), int((x + 34) * scale), int((y + 34) * scale)],
            fill=node_color,
            outline=(255, 240, 190, 255),
            width=max(1, int(5 * scale)),
        )

    # Shield-like evidence boundary.
    shield = [
        (int(742 * scale), int(475 * scale)),
        (int(844 * scale), int(520 * scale)),
        (int(828 * scale), int(686 * scale)),
        (int(742 * scale), int(758 * scale)),
        (int(656 * scale), int(686 * scale)),
        (int(640 * scale), int(520 * scale)),
    ]
    draw.polygon(shield, fill=(18, 96, 109, 255), outline=(166, 215, 209, 255))
    draw.line(
        [(int(694 * scale), int(612 * scale)), (int(728 * scale), int(650 * scale)), (int(798 * scale), int(568 * scale))],
        fill=(244, 250, 248, 255),
        width=max(1, int(18 * scale)),
        joint="curve",
    )

    return canvas


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    icon = generate_icon(BASE_SIZE)
    png_path = OUT_DIR / "bencao-evidence-icon.png"
    ico_path = OUT_DIR / "bencao-evidence-icon.ico"

    icon.save(png_path)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    ico_images = [icon.resize((s, s), Image.Resampling.LANCZOS) for s in sizes]
    ico_images[-1].save(ico_path, sizes=[(s, s) for s in sizes], append_images=ico_images[:-1])

    print(png_path)
    print(ico_path)


if __name__ == "__main__":
    main()
