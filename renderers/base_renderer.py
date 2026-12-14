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
        self.canvas = pygame.Surface((self.width, self.height))
        self.canvas.fill(self.bg_color)
        self.trail_surface = pygame.Surface((self.width, self.height))
        self.trail_surface.set_alpha(trail_alpha)
        self.trail_surface.fill(self.bg_color)

    def fade_trail(self) -> None:
        """Esvaeix el fotograma anterior cap al color de fons (efecte rastre).

        La barreja alfa en enters fa que els canals que queden per sota del fons no hi
        arribin mai (s'encallen uns 6 punts per sota i deixen marques fosques).
        El BLEND_RGB_MAX els porta com a mínim fins al color de fons.
        """
        self.canvas.blit(self.trail_surface, (0, 0))
        self.canvas.fill(self.bg_color, special_flags=pygame.BLEND_RGB_MAX)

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
