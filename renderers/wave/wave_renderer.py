from collections import deque
import pygame
import math
import random
import time

from renderers.base_renderer import BaseRenderer
from renderers.wave.bubble import Bubble
from renderers.wave.aero_background import AeroBackground

class WaveRenderer(BaseRenderer):
    """Mode onada: onada principal amb ecos retardats i bombolles."""

    def __init__(self, width: int = 800, height: int = 600, fullscreen: bool = False) -> None:
        """Inicialitza la finestra, el canvas i l'estat de l'onada."""
        super().__init__(width, height, trail_alpha=60, fullscreen=fullscreen)
        self.lags = [5, 10, 15] # frames de retard per cada eco
        self.phase = 0.0
        self.phase_history = deque(maxlen=max(self.lags) + 1)  # només cal guardar fins al retard més gran
        self.bubbles = [] # Llista de bombolles actives

        # Fons Frutiger Aero amb esferes que suren lentament, i color mitjà de la
        # franja central, que és cap on es fonen els ecos de l'onada
        self.aero = AeroBackground(width, height)
        self.start_time = time.perf_counter()
        self.set_background(self.aero.update(0.0))
        band = pygame.transform.average_color(self.background, (0, height // 3, width, height // 3))
        self.bg_color = tuple(band[:3])

    def render(self, bass: float, mid: float, treble: float, beat: bool) -> None:
        """Dibuixa un fotograma complet: onada principal, ecos retardats, bombolles i rastre del fotograma anterior."""
        # El fons només canvia quan alguna esfera s'ha mogut un píxel
        new_bg = self.aero.update(time.perf_counter() - self.start_time)
        if new_bg is not None:
            self.set_background(new_bg, reset_canvas=False)
        self.fade_trail()
        
        amplitude = 20 + mid * 80
        self.phase += 0.02
        self.phase_history.append((self.phase, amplitude))
        color = (235, 252, 255)  # blanc lleugerament aqua, com les vores de llum del fons
        
        # Dibuixem els ecos, cada un més apagat com més gran és el retard
        for idx, lag in enumerate(self.lags):
            if len(self.phase_history) > lag:
                past_phase, past_amplitude = self.phase_history[-1 - lag]
                echo_points = self.compute_wave_points(past_phase, past_amplitude)

                # Com més gran el retard, més apagat el color (barrejat cap al fons)
                fade = 1.0 - (idx + 1) / (len(self.lags) + 1)
                echo_color = tuple(int(c * fade + bg * (1 - fade)) for c, bg in zip(color, self.bg_color))

                pygame.draw.lines(self.canvas, echo_color, False, echo_points, width=2)

        # Onada principal       
        points = self.compute_wave_points(self.phase, amplitude)
        pygame.draw.lines(self.canvas, color, False, points, width=3)

        # Genera una bombolla nova de tant en tant
        if random.random() < 0.02:
            x = random.uniform(0, self.width)
            radius = random.uniform(3, 20)
            self.bubbles.append(Bubble(x=x, y=self.height, radius=radius))

        for bubble in self.bubbles:
            bubble.update()
            bubble.draw(self.canvas)

        self.bubbles = [b for b in self.bubbles if b.is_alive()]

        self.screen.blit(self.canvas, (0, 0))
        pygame.display.flip()
        self.clock.tick(60)

    def compute_wave_points(self, phase: float, amplitude: float, step: int = 8) -> list[tuple[int, int]]:
        """Calcula els punts de l'onada de so per a la visualització."""
        points = []
        for x in range(0, self.width + step, step):  # + step perquè arribi fins a la vora dreta
            y = self.height / 2 + amplitude * math.sin(0.02 * x + phase) + amplitude * 0.4 * math.sin(0.007 * x + phase * 1.3)
            points.append((x, int(y)))
        return points