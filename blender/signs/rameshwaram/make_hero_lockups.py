"""Horizontal lockups for the roof-edge billboard, rearranged from the official hero_footer.png
(mark + THE / RAMESHWARAM / CAFE): mark left, name block right. Colourways: gold (on maroon), brown (on cream)."""
from PIL import Image

src = Image.open("hero_footer.png").convert("RGBA")
mark = src.crop((0, 0, src.width, 940))
mark = mark.crop(mark.getbbox())
text = src.crop((0, 960, src.width, src.height))
text = text.crop(text.getbbox())
gap = 130
h = max(mark.height, text.height)
out = Image.new("RGBA", (mark.width + gap + text.width, h), (0, 0, 0, 0))
out.alpha_composite(mark, (0, (h - mark.height) // 2))
out.alpha_composite(text, (mark.width + gap, (h - text.height) // 2))
out.save("hero_lockup_brown.png")
gold = Image.new("RGBA", out.size, (226, 170, 66, 255))
gold.putalpha(out.getchannel("A"))
gold.save("hero_lockup_gold.png")
print(out.size)
