from abc import ABC, abstractmethod
import pygame

class BaseRenderer(ABC):
    """Classe base abstracta per als renderers."""

    def __init__(self, width: int, height: int, trail_alpha: int) -> None:
        self.width = width
        self.height = height

        # Si ja hi ha una finestra oberta (canvi de mode), la reutilitzem en lloc de
        # tancar-la i obrir-ne una de nova.
        if not pygame.get_init():
            pygame.init()
        screen = pygame.display.get_surface()
        if screen is None or screen.get_size() != (width, height):
            screen = pygame.display.set_mode((self.width, self.height), vsync=1)
        self.screen = screen
        pygame.display.set_caption("Mini Visualizer - OOP Architecture")
        self.clock = pygame.time.Clock()

        self.bg_color = (10, 10, 20)
        self.trail_alpha = trail_alpha
        self.canvas = pygame.Surface((self.width, self.height))
        background = pygame.Surface((self.width, self.height))
        background.fill(self.bg_color)
        self.set_background(background)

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
        """Processa la cua d'esdeveniments. Retorna False si surt, 'switch' si es vol canviar de mode, o True."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    return "switch"
        return True

    @abstractmethod
    def render(self, bass: float, mid: float, treble: float, beat: bool) -> None:
        """Mètode abstracte"""
        pass

    def close(self) -> None:
        """Tanca l'entorn gràfic"""
        pygame.quit()
