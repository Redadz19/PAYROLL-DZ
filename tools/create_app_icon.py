from PIL import Image, ImageDraw
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
APP.mkdir(exist_ok=True)
SIZE = 256
im = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(im)

# Distinctive PAYROLL DZ mark: deep-blue rounded tile, white document,
# teal salary bars and a gold currency accent.
d.rounded_rectangle((10, 10, 246, 246), radius=48, fill=(28, 68, 91, 255))
d.rounded_rectangle((58, 38, 194, 218), radius=16, fill=(248, 251, 252, 255))
d.rounded_rectangle((80, 65, 171, 78), radius=6, fill=(28, 68, 91, 255))
d.rounded_rectangle((80, 94, 158, 104), radius=5, fill=(135, 157, 168, 255))
d.rounded_rectangle((80, 119, 158, 129), radius=5, fill=(135, 157, 168, 255))
d.rounded_rectangle((80, 153, 105, 194), radius=6, fill=(20, 164, 146, 255))
d.rounded_rectangle((113, 139, 138, 194), radius=6, fill=(20, 164, 146, 255))
d.rounded_rectangle((146, 126, 171, 194), radius=6, fill=(20, 164, 146, 255))
d.ellipse((154, 34, 220, 100), fill=(230, 171, 65, 255), outline=(255,255,255,255), width=5)
d.text((170, 45), "D", fill=(28, 68, 91, 255), stroke_width=0)

png = APP / "payroll_dz_icon.png"
ico = APP / "payroll_dz_icon.ico"
im.save(png, format="PNG", optimize=True)
im.save(ico, format="ICO", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print(f"Created {png} and {ico}")
