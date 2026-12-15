import os
from abc import ABC, abstractmethod

# Quan pygame amplia la imatge a pantalla completa (mode SCALED), per defecte ho fa
# sense suavitzar ("nearest") i les vores fines es veurien pixelades. Ho demanem lineal.
# Ha d'anar abans d'inicialitzar el vídeo.
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")

import pygame

class BaseRenderer(ABC):
    """Classe base abstracta per als renderers."""

    # Mode de pantalla actual (amplada, alçada, pantalla completa), compartit entre renderers
    _display_mode = None

    def __init__(self, width: int, height: int, trail_alpha: int, fullscreen: bool = False) -> None:
        self.width = width
        self.height = height
        self.fullscreen = fullscreen

        if not pygame.get_init():
            pygame.init()
        self.screen = self._setup_display(width, height, fullscreen)
        pygame.display.set_caption("Mini Visualizer - OOP Architecture")
        self.clock = pygame.time.Clock()

        self.bg_color = (10, 10, 20)
        self.trail_alpha = trail_alpha
        self.canvas = pygame.Surface((self.width, self.height))
        background = pygame.Surface((self.width, self.height))
        background.fill(self.bg_color)
        self.set_background(background)

    @classmethod
    def _setup_display(cls, width: int, height: int, fullscreen: bool) -> pygame.Surface:
        """Obre la finestra o la pantalla completa, reutilitzant-la si el mode no ha canviat."""
        mode = (width, height, fullscreen)
        screen = pygame.display.get_surface()
        if screen is not None and cls._display_mode == mode:
            return screen   # canvi de renderer amb el mateix mode: mateixa finestra

        if screen is not None:
            # Canviar entre finestra i pantalla completa (SCALED) és més fiable
            # reiniciant només el subsistema de vídeo
            pygame.display.quit()
            pygame.display.init()

        if fullscreen:
            # SCALED: dibuixem a resolució baixa i SDL l'amplia a tota la pantalla (barat)
            screen = pygame.display.set_mode((width, height), pygame.FULLSCREEN | pygame.SCALED, vsync=1)
        else:
            screen = pygame.display.set_mode((width, height), vsync=1)
        pygame.mouse.set_visible(not fullscreen)
        cls._display_mode = mode
        return screen

    @staticmethod
    def fullscreen_size(base_height: int = 600) -> tuple[int, int]:
        """Resolució interna per a pantalla completa: alçada fixa i amplada segons la forma del monitor.

        Així la imatge omple tota la pantalla sense franges negres, i el cost de dibuix
        es manté baix encara que el monitor sigui gran.
        """
        if not pygame.get_init():
            pygame.init()
        desk_w, desk_h = pygame.display.get_desktop_sizes()[0]
        return round(base_height * desk_w / desk_h), base_height

    def set_background(self, surface: pygame.Surface, reset_canvas: bool = True) -> None:
        """Defineix el fons (color pla o imatge) cap al qual s'esvaeix l'estela.

        Amb reset_canvas=False es canvia el fons sense esborrar el que ja hi ha dibuixat
        (per a fons animats: l'estela es fon de mica en mica cap al fons nou).
        """
        self.background = surface.convert()
        self.trail_surface = self.background.copy()
        self.trail_surface.set_alpha(self.trail_alpha)
        if reset_canvas:
            self.canvas.blit(self.background, (0, 0))

    def fade_trail(self) -> None:
        """Esvaeix el fotograma anterior cap al color de fons (efecte rastre).

        La barreja alfa en enters fa que els canals que queden per sota del fons no hi
        arribin mai (s'encallen uns 6 punts per sota i deixen marques fosques).
        El BLEND_RGB_MAX els porta com a mínim fins al fons. Conseqüència: el que es
        dibuixi més fosc que el fons no es veurà; els elements han de ser més clars.
        """
        self.canvas.blit(self.trail_surface, (0, 0))
        self.canvas.blit(self.background, (0, 0), special_flags=pygame.BLEND_RGB_MAX)

    def process_events(self) -> bool | str:
        """Processa la cua d'esdeveniments.

        Retorna False si surt, 'switch' si es vol canviar de mode, 'fullscreen' si es vol
        alternar la pantalla completa (F11 o F; Esc en surt), o True.
        """
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    return "switch"
                if event.key in (pygame.K_F11, pygame.K_f):
                    return "fullscreen"
                if event.key == pygame.K_ESCAPE and self.fullscreen:
                    return "fullscreen"
        return True

    @abstractmethod
    def render(self, bass: float, mid: float, treble: float, beat: bool) -> None:
        """Mètode abstracte"""
        pass

    def close(self) -> None:
        """Tanca l'entorn gràfic"""
        pygame.quit()
