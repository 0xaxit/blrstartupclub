"""Bake a tangent-space (OpenGL) normal map from the painted atlas: height ≈ blurred luminance.

    python normal.py   (needs numpy + Pillow) -> temple_atlas_nrm.png (1024²)
"""

import numpy as np
from PIL import Image, ImageFilter

STRENGTH = 3.0
SIZE = 1024

img = Image.open("temple_atlas.png").convert("L").resize((SIZE, SIZE), Image.LANCZOS)
height = np.asarray(img.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
dx = np.zeros_like(height)
dy = np.zeros_like(height)
dx[:, 1:-1] = (height[:, 2:] - height[:, :-2]) * 0.5
dy[1:-1, :] = (height[2:, :] - height[:-2, :]) * 0.5
nx = -dx * STRENGTH
ny = dy * STRENGTH  # image rows grow downwards; OpenGL green points up
nz = np.ones_like(height)
length = np.sqrt(nx * nx + ny * ny + nz * nz)
rgb = np.stack([nx / length, ny / length, nz / length], axis=-1) * 0.5 + 0.5
Image.fromarray((rgb * 255).astype(np.uint8)).save("temple_atlas_nrm.png")
