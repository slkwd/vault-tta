from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 1024
GREEN = (120, 255, 130)
DIM_GREEN = (60, 160, 70)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# cassa del monitor (squircle scuro, margini stile icone macOS)
m = 90
d.rounded_rectangle([m, m, S - m, S - m], radius=190, fill=(38, 40, 38, 255))
d.rounded_rectangle([m, m, S - m, S - m], radius=190, outline=(70, 74, 70, 255), width=6)

# schermo (verde-nero, incassato)
b = 78
sx0, sy0, sx1, sy1 = m + b, m + b, S - m - b, S - m - b - 50
d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=110, fill=(6, 16, 8, 255))

# fessura "vault" sotto lo schermo
d.rounded_rectangle([S // 2 - 110, sy1 + 22, S // 2 + 110, sy1 + 40], radius=9, fill=(20, 22, 20, 255))

# testo con glow
def load_font(size):
    for path, idx in (("/System/Library/Fonts/Menlo.ttc", 1), ("/System/Library/Fonts/Menlo.ttc", 0),
                      ("/System/Library/Fonts/SFNSMono.ttf", 0)):
        try:
            return ImageFont.truetype(path, size, index=idx)
        except Exception:
            continue
    return ImageFont.load_default()

txt = Image.new("RGBA", (S, S), (0, 0, 0, 0))
td = ImageDraw.Draw(txt)

f_big = load_font(290)
f_small = load_font(74)

cx = (sx0 + sx1) // 2
# TTA centrato
bb = td.textbbox((0, 0), "TTA", font=f_big)
tw, th = bb[2] - bb[0], bb[3] - bb[1]
ty = sy0 + (sy1 - sy0 - th) // 2 - bb[1] - 70
td.text((cx - tw // 2, ty), "TTA", font=f_big, fill=GREEN)

# riga sotto: TERMINAL + cursore a blocco
line2 = "TERMINAL"
bb2 = td.textbbox((0, 0), line2, font=f_small)
tw2 = bb2[2] - bb2[0]
y2 = ty + th + 110
td.text((cx - tw2 // 2, y2), line2, font=f_small, fill=DIM_GREEN)
cur_x = cx + tw2 // 2 + 18
td.rectangle([cur_x, y2 + 8, cur_x + 40, y2 + 78], fill=GREEN)

# glow: due passate di blur sotto il testo nitido
glow = txt.filter(ImageFilter.GaussianBlur(22))
glow2 = txt.filter(ImageFilter.GaussianBlur(7))
img.alpha_composite(glow)
img.alpha_composite(glow2)
img.alpha_composite(txt)

# scanline solo dentro lo schermo
scan = Image.new("RGBA", (S, S), (0, 0, 0, 0))
sd = ImageDraw.Draw(scan)
for y in range(sy0 + 6, sy1 - 6, 7):
    sd.line([(sx0 + 8, y), (sx1 - 8, y)], fill=(0, 0, 0, 70), width=2)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([sx0, sy0, sx1, sy1], radius=110, fill=255)
img.paste(Image.alpha_composite(img.crop((0, 0, S, S)), scan), (0, 0), mask)

img.save("/tmp/vault-tta-icon/icon_1024.png")
print("saved")
