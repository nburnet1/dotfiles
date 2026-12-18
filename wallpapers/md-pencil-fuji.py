"""Draw the MD Pencil wallpaper. Run with Python, Pillow and NumPy."""
from pathlib import Path
import random
import numpy as np
from PIL import Image, ImageDraw

random.seed(1928)
rng = np.random.default_rng(1928)
rand = random.uniform
W, H = 3840, 2160
x = np.arange(W)
lake, summit, sun = 1460, 2050, 2780
paper = (28, 30, 30)
cream, blue, grey, orange = (233, 229, 211), (165, 220, 223), (167, 169, 158), (241, 139, 73)
im = Image.new("RGB", (W, H), paper)
pen = ImageDraw.Draw(im, "RGBA")


def grain(period, strength):
    points = np.arange(0, W + period, period)
    return np.interp(x, points, rng.normal(0, strength, len(points)))


def stroke(a, b, pigment, opacity, width=1):
    pen.line([a, b], pigment + (int(opacity),), width)


# Low, almost erased streaks of chalk in the sky.
for _ in range(28):
    cx, cy = rand(0, W), rand(670, 1250)
    for _ in range(65):
        u, v = random.gauss(cx, 135), random.gauss(cy, 4)
        stroke((u, v), (u + rand(20, 320), v + rand(-2, 2)), grey, rand(2, 10))

# Burnish the sun in overlapping diagonal passes.
for _ in range(4500):
    a = rand(-1, 1)
    b = (1 - a*a)**.5
    def point(t):
        return (sun + 136*(.8*a + .6*t), 805 + 136*(.6*a - .8*t))
    stroke(point(-b + rand(-.02, .04)), point(b + rand(-.03, .01)),
           random.choice([orange, orange, orange, (227, 113, 49)]), rand(40, 125))

# Draw Fuji one contour at a time, with tapering snow gullies.
distance = np.maximum(0, abs(x - summit) - 65)
ridge = 748 + 790*(1 - np.exp(-distance/800)) + grain(92, 6) + grain(17, 3) + grain(4, 1.3)
ridge += np.where(x < summit, distance*.044, 0)
snow = 930 + grain(120, 48) + grain(22, 24) + grain(6, 10)
pen.polygon([(0, lake), *zip(x.tolist(), ridge.tolist()), (W, lake)], fill=(34, 43, 44))
for i in range(350, 3600):
    y = ridge[i]
    sign = -1 if i < summit else 1
    length = rand(10, 250)
    tilt = (i - summit)/460 + rand(-.25, .25)
    density = max(0, 1 - (y - 750)/760)
    stroke((i, y), (i + length*tilt, y + length), blue, rand(4, 47)*density)
    if snow[i] > y:
        depth = (snow[i] - y)*rand(.15, 1)
        stroke((i, y), (i + tilt*depth, y + depth), cream if sign > 0 else blue, rand(45, 185))
    stroke((i, y), (i, y + rand(2, 11)), cream if sign > 0 else blue, rand(26, 155))
for _ in range(170):
    i = int(rand(1500, 2600))
    v = ridge[i]
    u = i
    color = random.choice([paper, paper, blue, cream])
    for j in range(random.randint(3, 17)):
        dx = (u - summit)*.039 + rand(-14, 14)
        dy = rand(6, 24)
        for _ in range(4):
            w = rand(-6, 6)
            stroke((u+w, v), (u+dx+w, v+dy), color, rand(9, 76)*(1-j/18), 2)
        u, v = u+dx, v+dy

# Hazy receding foothills, lake and the narrow broken path of reflected light.
for n in range(4):
    hill = 1210 + n*82 - abs(x-2000)*.13 + grain(390, 62) + grain(100, 15) + grain(9, 3)
    color = [(62, 77, 76), (49, 64, 65), (38, 50, 51), (23, 30, 31)][n]
    for i in range(W):
        y = hill[i]
        if y < lake:
            stroke((i, y), (i, lake), color, 255)
            stroke((i, y), (i - rand(1, 46), y + rand(1, 110)), grey, rand(2, 17))
            stroke((i, y), (i, y - rand(1, 3 + n**2)), color, 220)
pen.rectangle((0, lake, W, H), fill=paper)
for _ in range(8200):
    depth = rand(0, 1)**2
    u, v = rand(0, W), lake + depth * 710
    stroke((u, v), (u + rand(2, 145), v + rand(-1, 1)), blue, rand(5, 60)*(1-depth))
for _ in range(630):
    d = rand(0, 440)
    u, v = random.gauss(sun, 24 + d*.31), lake + d
    w = rand(1, 44)
    stroke((u-w, v), (u+w, v + rand(-1, 1)), orange, rand(18, 200)*(1-d/440), 2)


def pine(u, base, h):
    ink = (14, 18, 18)
    lean = rand(-.07, .09)
    for j in range(65):
        fraction = j/65
        v = base - h*(1-fraction*.93)
        center = u + (base-v)*lean
        stroke((center, v), (u, base), ink, 255, int(1+h*fraction*.018))
        width = h*(.015+.18*fraction)*rand(.38, 1.25)*(-1 if j%2 else 1)
        for _ in range(30):
            f = rand(0, 1)
            a = center + f*width
            b = v + h*(.049*f + rand(-.015, .015))
            stroke((center, v), (a, b), ink, 240, 2)
            stroke((a, b), (a + rand(-.03, .03)*h, b - rand(.003, .046)*h), ink, 230, 2)


shore = 1790 - 450*np.exp(-x/730) + grain(200, 26) + grain(18, 7)
for i in range(0, 1150, 4):
    pine(i, shore[i]+8, rand(28, 268)*(1-i/1230))
for i, h in [(40, 702), (195, 465), (320, 660), (375, 475), (521, 364), (707, 390), (854, 237)]:
    pine(i, shore[i]+15, h)
for i in range(1600):
    v = shore[i]
    end = 1850 - i*.06 + rand(-14, 14) - max(0, i-1420)*.52
    if end > v:
        stroke((i, v), (i, end), (14, 18, 18), 255)
        stroke((i, end), (i + rand(-40, 40), end + rand(1, 74)), (14, 18, 18), 95)

# Paper tooth shows through both the blank areas and dense pigment.
pixels = np.asarray(im).astype("float32")
noise = rng.standard_normal((H, W), dtype=np.float32)
pixels += noise[:, :, None] * (2.8 + pixels * .093)
result = Image.fromarray(np.clip(pixels, 0, 255).astype("uint8"))
result.save(Path(__file__).with_suffix(".jpg"), quality=94, subsampling=0)
