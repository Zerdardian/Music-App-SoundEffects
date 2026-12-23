"""Draw the plugin's PNG icons (action list, default key images, plugin icon): python streamdeck/make_icons.py
Uses Windows' own Segoe Fluent Icons font, the same one the plugin draws the live keys with."""

import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "com.musicplayer.soundeffects.sdPlugin", "imgs")
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
ICON_FONT = next(p for p in (os.path.join(FONTS, "SegoeIcons.ttf"), os.path.join(FONTS, "segmdl2.ttf")) if os.path.exists(p))
BG, ACCENT, FG, LIST_GREY = "#181a20", "#e8813a", "#ffffff", "#d8d8d8"
# The same as G in plugin/plugin.js.
GLYPHS = {"sound": "\uEA8F", "stop": "\uE71A", "volume": "\uE995", "viewers": "\uE716", "again": "\uE72C", "music": "\uEC4F",
          "volumedial": "\uE995", "boarddial": "\uE8D6"}


def glyph_image(size, glyph, color, bg=None, scale=0.6):
    image = Image.new("RGBA", (size, size), bg or (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.text((size / 2, size / 2), glyph, font=ImageFont.truetype(ICON_FONT, max(8, round(size * scale))), fill=color, anchor="mm")
    return image


def save_pair(name, make, size):
    make(size).save(os.path.join(OUT, f"{name}.png"))
    make(size * 2).save(os.path.join(OUT, f"{name}@2x.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    for kind, glyph in GLYPHS.items():
        save_pair(f"action-{kind}", lambda s, g=glyph: glyph_image(s, g, LIST_GREY, scale=0.8), 20)
        save_pair(f"key-{kind}", lambda s, g=glyph: glyph_image(s, g, FG, BG, scale=0.48), 72)

    def plugin_icon(size):
        image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=size * 0.2, fill=ACCENT)
        draw.text((size / 2, size * 0.53), "\uEA8F", font=ImageFont.truetype(ICON_FONT, round(size * 0.58)), fill="#000000", anchor="mm")
        return image
    save_pair("plugin-icon", plugin_icon, 256)
    save_pair("category-icon", lambda s: glyph_image(s, "\uEA8F", LIST_GREY, scale=0.85), 28)
    print("Icons written to", OUT)


if __name__ == "__main__":
    main()
