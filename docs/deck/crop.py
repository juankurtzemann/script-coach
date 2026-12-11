"""Crop the 800x500 app screenshots to their center so the UI reads at slide size."""
import sys
from PIL import Image

BOX = (150, 60, 650, 500)  # x0, y0, x1, y1 in the 800x500 capture
for name in sys.argv[1:]:
    Image.open(f"img/{name}.png").crop(BOX).save(f"img/{name}_c.png")
