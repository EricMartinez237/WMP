"""
Fons estàtic d'estètica "Frutiger Aero" per al mode onada.

Es calcula una sola vegada en arrencar (numpy) i després només es copia a cada
fotograma, així que no costa res durant l'execució.

Composició: un degradat aqua de fons i unes quantes formes "de vidre" grans
(esferes brillants) amb ombrejat suau, una vora fina de llum i un reflex especular.
"""
import numpy as np
import pygame

# Paleta (RGB 0-1)
SKY_TOP = np.array([0.56, 0.85, 0.95])
SKY_BOTTOM = np.array([0.16, 0.55, 0.74])
GLASS_DEEP = np.array([0.01, 0.20, 0.36])
GLASS_LIT = np.array([0.45, 0.86, 0.95])
WHITE = np.array([1.0, 1.0, 1.0])

# Esferes: (centre x, centre y, radi, direcció de la llum dins l'esfera, intensitat del reflex)
# Les coordenades són relatives a una finestra de 800x600 i s'escalen a la mida real.
SPHERES = [
    (560, -150, 410, (-0.45, 0.89), 0.30),   # gran, a dalt a la dreta
    (140, 830, 440, (0.55, -0.83), 0.22),    # gran, a baix a l'esquerra
    (700, 470, 105, (-0.60, -0.80), 0.45),   # gota petita, a la dreta
]


def _blend(base: np.ndarray, color: np.ndarray, amount: np.ndarray) -> np.ndarray:
    """Barreja 'color' sobre 'base' amb una quantitat per píxel (0-1)."""
    a = amount[..., None]
    return base * (1.0 - a) + color * a


def build_background(width: int, height: int) -> pygame.Surface:
    """Genera el fons i el retorna com a Surface de pygame."""
    sx, sy = width / 800.0, height / 600.0
    s = min(sx, sy)
    Y, X = np.mgrid[0:height, 0:width].astype(np.float32)

    # 1. Degradat de cel aqua, una mica en diagonal
    t = np.clip((Y / height) * 0.8 + (X / width) * 0.2, 0.0, 1.0)
    img = _blend(np.broadcast_to(SKY_TOP, (height, width, 3)).copy(), SKY_BOTTOM, t)

    # Resplendor suau a dalt a l'esquerra (la "llum" de l'escena)
    glow = np.exp(-(((X - 0.15 * width) / (0.55 * width)) ** 2 + ((Y - 0.05 * height) / (0.6 * height)) ** 2))
    img = _blend(img, WHITE, 0.22 * glow)

    for cx, cy, r, (lx, ly), gloss in SPHERES:
        cx, cy, r = cx * sx, cy * sy, r * s
        dx, dy = X - cx, Y - cy
        d = np.sqrt(dx * dx + dy * dy) - r          # distància amb signe a la vora (<0 = dins)

        # Ombra suau fora de l'esfera, que la separa del fons
        outside = d > 0
        shadow = np.where(outside, np.exp(-d / (20 * s)) * 0.45, 0.0)
        img = _blend(img, GLASS_DEEP * 0.6, shadow)

        # Ombrejat interior: fosc al costat contrari de la llum, clar al costat il·luminat
        lit = np.clip(0.5 + 0.5 * (dx * lx + dy * ly) / r, 0.0, 1.0) ** 1.2
        fill = _blend(np.broadcast_to(GLASS_DEEP, img.shape).copy(), GLASS_LIT, lit)
        # Llum interior que s'acumula a prop de la vora (efecte vidre)
        inner = np.exp(np.minimum(d, 0) / (22 * s)) * (0.25 + 0.75 * lit)
        fill = _blend(fill, WHITE, 0.55 * inner)
        # Reflex especular el·líptic cap a la zona il·luminada
        hx, hy = cx + lx * r * 0.55, cy + ly * r * 0.55
        spec = np.exp(-(((X - hx) / (0.35 * r)) ** 2 + ((Y - hy) / (0.18 * r)) ** 2))
        fill = _blend(fill, WHITE, gloss * spec)

        coverage = np.clip(0.5 - d, 0.0, 1.0)       # vora antialiased d'1 píxel
        img = _blend(img, fill, coverage)

        # Vora fina de llum, més intensa al costat il·luminat
        rim = np.exp(-(d / (1.3 * max(s, 0.6))) ** 2) * (0.35 + 0.65 * lit)
        img = _blend(img, WHITE, 0.9 * rim)

    # Vinyeta molt lleu per centrar la mirada
    vx, vy = (X / width - 0.5) * 2, (Y / height - 0.5) * 2
    vignette = np.clip((vx * vx + vy * vy) * 0.5, 0.0, 1.0) ** 1.5
    img = img * (1.0 - 0.18 * vignette[..., None])

    # Una mica de soroll (dithering) per evitar franges als degradats
    img = img * 255.0 + np.random.default_rng(7).uniform(-0.5, 0.5, img.shape)
    rgb = np.clip(img, 0, 255).astype(np.uint8)
    return pygame.surfarray.make_surface(rgb.transpose(1, 0, 2))
