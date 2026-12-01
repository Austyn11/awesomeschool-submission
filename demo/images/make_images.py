"""샘플 교육의 대표 이미지를 만든다. 직접 그린 도형만 쓴다(사진, 글자, 남의 그림 없음).

    uv run python demo/images/make_images.py

만든 PNG는 저장소에 들어 있다. 이 파일은 그림을 다시 만들 때만 실행한다.
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = (1200, 630)
HERE = Path(__file__).resolve().parent

# 교육의 슬러그: (배경의 위쪽 색, 아래쪽 색, 도형의 색)
PALETTES = {
    "ai-literacy-basics": ((29, 95, 209), (120, 170, 240), (255, 255, 255)),
    "generative-ai-at-work": ((20, 110, 100), (130, 200, 180), (255, 250, 230)),
    "digital-safety": ((70, 60, 140), (170, 160, 220), (255, 240, 250)),
    "data-thinking": ((150, 90, 30), (235, 190, 120), (255, 255, 245)),
    "prompt-writing": ((180, 60, 90), (240, 160, 170), (255, 245, 240)),
    "ai-ethics": ((40, 70, 90), (140, 180, 200), (245, 250, 255)),
    "media-literacy": ((110, 110, 30), (210, 210, 130), (255, 255, 240)),
    "coding-first-steps": ((30, 120, 60), (150, 215, 160), (245, 255, 245)),
}


def draw(slug: str, colours) -> None:
    upper, lower, shape = colours
    width, height = SIZE
    image = Image.new("RGB", SIZE)
    pixels = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / (height - 1)
        colour = tuple(round(a + (b - a) * ratio) for a, b in zip(upper, lower, strict=True))
        pixels.line([(0, y), (width, y)], fill=colour)

    overlay = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    shapes = ImageDraw.Draw(overlay)
    seed = sum(ord(letter) for letter in slug)
    for index in range(7):
        radius = 60 + (seed * (index + 3)) % 150
        x = (seed * (index + 1) * 37) % width
        y = (seed * (index + 2) * 53) % height
        shapes.ellipse(
            [x - radius, y - radius, x + radius, y + radius],
            fill=(*shape, 26 + index * 6),
        )
    for index in range(5):
        y = 90 + index * 110 + seed % 40
        shapes.line([(0, y), (width, y - 140)], fill=(*shape, 40), width=3)

    Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB").save(
        HERE / f"{slug}.png", optimize=True
    )


if __name__ == "__main__":
    for slug, colours in PALETTES.items():
        draw(slug, colours)
