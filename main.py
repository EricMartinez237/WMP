"""
Mini Music Visualizer (Modular POO)
-----------------------------------
Estructura orientada a objectes per separar el pipeline del processament d'àudio (DSP)
de la capa de presentació/renderitzat amb Pygame.
"""

from audio.audio_analyzer import AudioAnalyzer
from renderers.circle.circle_renderer import VisualizerRenderer
from renderers.base_renderer import BaseRenderer
from renderers.wave.wave_renderer import WaveRenderer

WINDOW_SIZE = (800, 600)
START_FULLSCREEN = False  # posar a True per arrencar directament a pantalla completa


def main():
    # Instancies els dos components principals
    analyzer = AudioAnalyzer(chunk_size=2048, attack_time=0.03, release_time=0.15)

    # Llista de modes disponibles per anar alternant
    renderer_classes = [WaveRenderer, VisualizerRenderer]
    current_index = 0
    fullscreen = START_FULLSCREEN

    def create_renderer():
        """Crea el renderer actual amb la mida que toca (finestra o pantalla completa)."""
        width, height = BaseRenderer.fullscreen_size(WINDOW_SIZE[1]) if fullscreen else WINDOW_SIZE
        return renderer_classes[current_index](width=width, height=height, fullscreen=fullscreen)

    renderer = create_renderer()

    running = True
    analyzer.start()
    try:
        while running:
            # 1. Entrada d'usuari (gestió d'esdeveniments i canvi de mode)
            action = renderer.process_events()
            if action is False:
                running = False
                break
            elif action == "switch":
                # No tanquem pygame: el nou renderer reutilitza la mateixa finestra
                current_index = (current_index + 1) % len(renderer_classes)
                renderer = create_renderer()  # Obrim el nou mode
            elif action == "fullscreen":
                # Alternem finestra / pantalla completa i refem el renderer a la mida nova
                fullscreen = not fullscreen
                renderer = create_renderer()
 
            # 2. Captura i Processament DSP
            bass, mid, treble = analyzer.get_values()
            beat = analyzer.get_beat()

            # 3. Presentació / Renderitzat
            renderer.render(bass, mid, treble, beat)
    finally:
        # Garantim l'alliberament net de recursos
        analyzer.close()
        renderer.close()


if __name__ == "__main__":
    main()