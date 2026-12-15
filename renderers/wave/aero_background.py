"""
Fons d'estètica "Frutiger Aero" per al mode onada.

Les capes (cel i esferes de vidre) es calculen una sola vegada en arrencar (numpy).
Cada esfera flota molt lentament en un eix (com una boia). Perquè el moviment sigui
suau i no a salts d'un píxel, de cada esfera es precalculen SUBPIXEL_STEPS versions
desplaçades fraccions de píxel; durant l'execució només cal triar la versió que toca
i copiar-la, així que és tan barat com un fons estàtic.

Composició: un degradat aqua de fons i unes quantes formes "de vidre" grans
(esferes brillants) amb ombrejat suau, una vora fina de llum i un reflex especular.
"""
import math
import numpy as np
import pygame

# Paleta (RGB 0-1)
SKY_TOP = np.array([0.56, 0.85, 0.95])
SKY_BOTTOM = np.array([0.16, 0.55, 0.74])
GLASS_DEEP = np.array([0.01, 0.20, 0.36])
GLASS_LIT = np.array([0.45, 0.86, 0.95])
WHITE = np.array([1.0, 1.0, 1.0])

# Esferes: (centre x, centre y, radi, direcció de la llum dins l'esfera, intensitat del reflex,
#           flotació: (eix "x" o "y", amplitud en píxels, període en segons))
# Les coordenades són relatives a una finestra de 800x600 i s'escalen a la mida real.
SPHERES = [
    (560, -150, 410, (-0.45, 0.89), 0.30, ("y", 7, 75.0)),    # gran, a dalt a la dreta
    (140, 830, 440, (0.55, -0.83), 0.22, ("x", 8, 90.0)),     # gran, a baix a l'esquerra
    (700, 470, 105, (-0.60, -0.80), 0.45, ("y", 9, 55.0)),    # gota petita (més a prop, es mou més)
]

SHADOW_MARGIN = 110  # fins on arriba l'ombra exterior d'una esfera (píxels a 800x600)
SUBPIXEL_STEPS = 8   # precisió del moviment: 8 = passos de 1/8 de píxel


def _blend(base: np.ndarray, color: np.ndarray, amount: np.ndarray) -> np.ndarray:
    """Barreja 'color' sobre 'base' amb una quantitat per píxel (0-1)."""
    a = amount[..., None]
    return base * (1.0 - a) + color * a


def _over(dst_c: np.ndarray, dst_a: np.ndarray, src_c: np.ndarray, src_a: np.ndarray):
    """Operador 'over' entre dues capes amb alfa (colors sense premultiplicar)."""
    out_a = src_a + dst_a * (1.0 - src_a)
    safe = np.where(out_a > 1e-6, out_a, 1.0)[..., None]
    out_c = (src_c * src_a[..., None] + dst_c * (dst_a * (1.0 - src_a))[..., None]) / safe
    return out_c, out_a


def _dither(rgb01: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Passa de 0-1 a uint8 amb una mica de soroll per evitar franges als degradats."""
    img = rgb01 * 255.0 + rng.uniform(-0.5, 0.5, rgb01.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


class AeroBackground:
    """Genera les capes del fons i en compon la versió actual segons el temps."""

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        sx, sy = width / 800.0, height / 600.0
        self.s = min(sx, sy)
        self.rng = np.random.default_rng(7)

        self.sky = self._build_sky()
        self.vignette = self._build_vignette()

        # Cada esfera: (versions desplaçades, posició base, eix, amplitud, període, fase)
        self.spheres = []
        for cx, cy, r, light, gloss, (axis, amp, period) in SPHERES:
            amp = amp * self.s
            margin = int(math.ceil(amp)) + 2
            built = self._build_sphere(cx * sx, cy * sy, r * self.s, light, gloss, margin)
            if built is not None:
                layer_c, layer_a, pos = built
                phases = self._make_phases(layer_c, layer_a, axis)
                phase = self.rng.uniform(0, 2 * math.pi)
                self.spheres.append((phases, pos, axis, amp, period, phase))

        self.surface = pygame.Surface((width, height)).convert()
        self._last_offsets = None

    # ---------- Construcció de capes (un sol cop) ----------

    def _build_sky(self) -> pygame.Surface:
        """Degradat de cel aqua amb un resplendor suau a dalt a l'esquerra."""
        w, h = self.width, self.height
        Y, X = np.mgrid[0:h, 0:w].astype(np.float32)
        t = np.clip((Y / h) * 0.8 + (X / w) * 0.2, 0.0, 1.0)
        img = _blend(np.broadcast_to(SKY_TOP, (h, w, 3)).copy(), SKY_BOTTOM, t)
        glow = np.exp(-(((X - 0.15 * w) / (0.55 * w)) ** 2 + ((Y - 0.05 * h) / (0.6 * h)) ** 2))
        img = _blend(img, WHITE, 0.22 * glow)
        return pygame.surfarray.make_surface(_dither(img, self.rng).transpose(1, 0, 2)).convert()

    def _build_vignette(self) -> pygame.Surface:
        """Vinyeta molt lleu (es multiplica sobre el fons compost)."""
        w, h = self.width, self.height
        Y, X = np.mgrid[0:h, 0:w].astype(np.float32)
        vx, vy = (X / w - 0.5) * 2, (Y / h - 0.5) * 2
        v = np.clip((vx * vx + vy * vy) * 0.5, 0.0, 1.0) ** 1.5
        factor = np.repeat((1.0 - 0.18 * v)[..., None], 3, axis=2)
        return pygame.surfarray.make_surface(_dither(factor, self.rng).transpose(1, 0, 2)).convert()

    def _build_sphere(self, cx, cy, r, light, gloss, margin):
        """Pinta una esfera de vidre (amb la seva ombra) en un sprite RGBA retallat."""
        s = self.s
        reach = r + SHADOW_MARGIN * s
        # Només calculem la part que pot arribar a veure's (pantalla + marge de deriva)
        x0 = max(int(math.floor(cx - reach)), -margin)
        x1 = min(int(math.ceil(cx + reach)), self.width + margin)
        y0 = max(int(math.floor(cy - reach)), -margin)
        y1 = min(int(math.ceil(cy + reach)), self.height + margin)
        if x1 <= x0 or y1 <= y0:
            return None, None

        Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        lx, ly = light
        dx, dy = X - cx, Y - cy
        d = np.sqrt(dx * dx + dy * dy) - r          # distància amb signe a la vora (<0 = dins)
        shape = d.shape

        # Ombra suau fora de l'esfera, que la separa del fons
        layer_c = np.broadcast_to(GLASS_DEEP * 0.6, shape + (3,)).copy()
        layer_a = np.where(d > 0, np.exp(-d / (20 * s)) * 0.45, 0.0)

        # Ombrejat interior: fosc al costat contrari de la llum, clar al costat il·luminat
        lit = np.clip(0.5 + 0.5 * (dx * lx + dy * ly) / r, 0.0, 1.0) ** 1.2
        fill = _blend(np.broadcast_to(GLASS_DEEP, shape + (3,)).copy(), GLASS_LIT, lit)
        # Llum interior que s'acumula a prop de la vora (efecte vidre)
        inner = np.exp(np.minimum(d, 0) / (22 * s)) * (0.25 + 0.75 * lit)
        fill = _blend(fill, WHITE, 0.55 * inner)
        # Reflex especular el·líptic cap a la zona il·luminada
        hx, hy = cx + lx * r * 0.55, cy + ly * r * 0.55
        spec = np.exp(-(((X - hx) / (0.35 * r)) ** 2 + ((Y - hy) / (0.18 * r)) ** 2))
        fill = _blend(fill, WHITE, gloss * spec)

        coverage = np.clip(0.5 - d, 0.0, 1.0)       # vora antialiased d'1 píxel
        layer_c, layer_a = _over(layer_c, layer_a, fill, coverage)

        # Vora fina de llum, més intensa al costat il·luminat
        rim = np.exp(-(d / (1.3 * max(s, 0.6))) ** 2) * (0.35 + 0.65 * lit) * 0.9
        layer_c, layer_a = _over(layer_c, layer_a, np.broadcast_to(WHITE, shape + (3,)), rim)

        return layer_c, layer_a, (x0, y0)

    def _make_phases(self, layer_c: np.ndarray, layer_a: np.ndarray, axis: str) -> list:
        """Crea SUBPIXEL_STEPS versions de l'esfera desplaçades k/SUBPIXEL_STEPS de píxel en l'eix.

        La interpolació es fa amb el color premultiplicat per l'alfa, que és la manera
        correcta de desplaçar una imatge semitransparent sense que surtin vores estranyes.
        """
        ax = 0 if axis == "y" else 1                          # eix numpy (files = y, columnes = x)
        pad = [(0, 0), (0, 0), (0, 0)]
        pad[ax] = (1, 1)
        pre = np.concatenate([layer_c * layer_a[..., None], layer_a[..., None]], axis=2)
        pre = np.pad(pre, pad)                                 # una fila/columna buida a cada costat
        n = pre.shape[ax]
        phases = []
        for k in range(SUBPIXEL_STEPS):
            f = k / SUBPIXEL_STEPS
            # desplaçament de f píxels cap a la direcció positiva de l'eix
            prev = np.take(pre, range(0, n - 1), axis=ax)
            cur = np.take(pre, range(1, n), axis=ax)
            shifted = cur * (1.0 - f) + prev * f
            alpha = shifted[..., 3]
            color = shifted[..., :3] / np.where(alpha > 1e-6, alpha, 1.0)[..., None]
            h, w = alpha.shape
            rgba = np.empty((h, w, 4), dtype=np.uint8)
            rgba[..., :3] = _dither(color, self.rng)
            rgba[..., 3] = np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)
            phases.append(pygame.image.frombuffer(rgba.tobytes(), (w, h), "RGBA").convert_alpha())
        return phases

    # ---------- Composició (només quan cal) ----------

    def _offsets(self, t: float) -> tuple:
        """Desplaçament actual de cada esfera, en passos de 1/SUBPIXEL_STEPS de píxel.

        Barreja dues ones lentes (períodes en proporció àuria) perquè el balanceig
        sigui orgànic i no sembli un pèndol mecànic.
        """
        offsets = []
        for _, _, _, amp, period, ph in self.spheres:
            w = 2 * math.pi * t / period
            off = amp * (0.75 * math.sin(w + ph) + 0.25 * math.sin(w / 1.618 + ph * 2.3))
            offsets.append(round(off * SUBPIXEL_STEPS))
        return tuple(offsets)

    def update(self, t: float) -> pygame.Surface | None:
        """Retorna el fons nou si alguna esfera ha avançat des de l'últim cop; si no, None."""
        offsets = self._offsets(t)
        if offsets == self._last_offsets:
            return None
        self._last_offsets = offsets

        self.surface.blit(self.sky, (0, 0))
        for (phases, (x0, y0), axis, *_), q in zip(self.spheres, offsets):
            whole, frac = divmod(q, SUBPIXEL_STEPS)   # píxels sencers i fracció (en passos)
            # La versió 'frac' ja porta desplaçats frac/STEPS de píxel; aquí hi sumem els sencers
            pos = (x0, y0 + whole) if axis == "y" else (x0 + whole, y0)
            self.surface.blit(phases[frac], pos)
        self.surface.blit(self.vignette, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        return self.surface
