"""Draw the app logo: lyric lines with one highlighted word-bar and a play mark. Writes logo.png and logo.ico."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

S = 1024
BG, INK, ACC, BLUE = (11, 11, 14), (243, 238, 228), (255, 74, 46), (42, 28, 255)
here = Path(__file__).resolve().parent

# soft colour glows behind, like the videos' backgrounds
glow = Image.new("RGB", (S, S), BG)
g = ImageDraw.Draw(glow)
g.ellipse((-260, -300, 520, 480), fill=(150, 40, 24))
g.ellipse((560, 520, 1300, 1260), fill=(30, 22, 150))
glow = glow.filter(ImageFilter.GaussianBlur(150))

art = glow.copy()
d = ImageDraw.Draw(art)
# four lyric lines of different lengths; the second is the "sung" one
x0, h, r = 190, 92, 46
lines = [(190, 560, INK), (300, 640, ACC), (410, 470, INK), (520, 380, INK)]
for y, w, col in lines:
    d.rounded_rectangle((x0, y, x0 + w, y + h), r, fill=col)
# play mark
cx, cy, t = 700, 660, 150
d.ellipse((cx - 222, cy - 222, cx + 222, cy + 222), fill=(14, 12, 20))  # gap so the mark reads apart from the lines
d.ellipse((cx - 190, cy - 190, cx + 190, cy + 190), fill=ACC)
d.polygon([(cx - t * 0.42, cy - t * 0.62), (cx - t * 0.42, cy + t * 0.62), (cx + t * 0.66, cy)], fill=BG)

# rounded-square mask
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), 220, fill=255)
logo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
logo.paste(art, (0, 0), mask)

logo.resize((256, 256), Image.LANCZOS).save(here / "logo.png")
logo.resize((64, 64), Image.LANCZOS).save(here / "logo64.png")
logo.save(here / "logo.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("logo written")
