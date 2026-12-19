# Copyright (c) 2026 Skitzelles - Bird Whistle
# SPDX-License-Identifier: MIT
"""Draws the Bird Whistle icon (a little cockatiel with music notes) -> icon.ico / icon.png."""
from PIL import Image, ImageDraw

S = 1024
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle([40, 40, S - 40, S - 40], 220, fill=(24, 120, 140))
d.rounded_rectangle([40, 40, S - 40, S // 2], 220, fill=(34, 150, 168))
d.rectangle([40, S // 2 - 200, S - 40, S // 2], fill=(34, 150, 168))
# body
d.ellipse([230, 420, 690, 900], fill=(236, 236, 228))
d.polygon([(300, 820), (180, 960), (420, 880)], fill=(200, 200, 190))
# head + crest
d.ellipse([300, 230, 620, 550], fill=(250, 226, 120))
for dx, h in ((0, 0), (60, 30), (120, 70)):
    d.polygon([(420 + dx, 260), (470 + dx, 90 + h), (500 + dx, 270)], fill=(245, 205, 70))
# cheek, eye, beak
d.ellipse([480, 390, 570, 470], fill=(240, 120, 70))
d.ellipse([440, 320, 490, 370], fill=(30, 30, 40))
d.ellipse([455, 330, 470, 345], fill=(255, 255, 255))
d.polygon([(600, 360), (700, 400), (600, 440)], fill=(120, 110, 100))
# wing
d.ellipse([300, 560, 600, 820], fill=(210, 210, 200))
d.ellipse([330, 600, 600, 840], fill=(236, 236, 228))
# music notes
for x, y in ((760, 330), (860, 210)):
    d.ellipse([x - 55, y + 120, x + 25, y + 180], fill=(255, 255, 255))
    d.rectangle([x + 5, y - 40, x + 25, y + 150], fill=(255, 255, 255))
d.polygon([(780, 290), (880, 170), (880, 210), (780, 330)], fill=(255, 255, 255))

im.save("icon.png")
im.save("icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
