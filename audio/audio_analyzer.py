
import math
import threading
import time
import numpy as np
import pyaudiowpatch as pyaudio
from collections import deque

class AudioAnalyzer:
    """Gestiona la captura d'àudio loopback (WASAPI) i el processament FFT."""

    def __init__(
        self,
        chunk_size: int = 2048,
        attack_time: float = 0.03,
        release_time: float = 0.15,
        beat_cooldown_s: float = 0.15,
    ) -> None:
        self.chunk_size = chunk_size
        # Constants de temps (en segons) del suavitzat que es fa a get_values():
        # attack = com de ràpid puja el valor, release = com de ràpid baixa.
        self.attack_time = attack_time
        self.release_time = release_time

        self.lock = threading.Lock()
        self.running = True
        self.thread = None
        self.beat_flag = False
        self.beat_cooldown = 0

        # Valors normalitzats (0-1) que escriu el fil d'àudio a cada lectura
        self.bass_t = 0.0
        self.mid_t = 0.0
        self.treble_t = 0.0

        # Valors suavitzats que llegeix el renderer (estat del filtre)
        self.bass_s = 0.0
        self.mid_s = 0.0
        self.treble_s = 0.0
        self._last_get = None

        self.bass_floor = self.bass_ceil = None
        self.mid_floor = self.mid_ceil = None
        self.treble_floor = self.treble_ceil = None

        # Inicialització de PyAudio i cerca de dispositiu Loopback
        self.p = pyaudio.PyAudio()
        self.stream, device = self._get_loopback_stream()

        self.rate = int(device["defaultSampleRate"])
        self.channels = device["maxInputChannels"]
        self.freqs = np.fft.rfftfreq(self.chunk_size, 1.0 / self.rate)
        # Finestra de Hann: redueix la fuga espectral entre bandes
        self.window = np.hanning(self.chunk_size).astype(np.float32)

        self.chunk_duration = self.chunk_size / self.rate
        self.bass_history = deque(maxlen=int(self.rate / self.chunk_size))
        # Cooldown del beat expressat en lectures senceres
        self.beat_cooldown_frames = max(1, math.ceil(beat_cooldown_s / self.chunk_duration))

    def _get_loopback_stream(self):
        """Cercador intern de dispositius de sortida activa (Loopback)."""
        wasapi_info = self.p.get_host_api_info_by_type(pyaudio.paWASAPI)
        default_speakers = self.p.get_device_info_by_index(
            wasapi_info["defaultOutputDevice"]
        )

        if not default_speakers.get("isLoopbackDevice", False):
            for loopback in self.p.get_loopback_device_info_generator():
                if default_speakers["name"] in loopback["name"]:
                    default_speakers = loopback
                    break
            else:
                raise RuntimeError(
                    "No s'ha trobat cap dispositiu de loopback per a la vostra sortida d'àudio."
                )

        stream = self.p.open(
            format=pyaudio.paFloat32,
            channels=default_speakers["maxInputChannels"],
            rate=int(default_speakers["defaultSampleRate"]),
            frames_per_buffer=self.chunk_size,
            input=True,
            input_device_index=default_speakers["index"],
        )
        return stream, default_speakers

    def _band_energy(
        self, fft_magnitudes: np.ndarray, low_hz: float, high_hz: float
    ) -> float:
        """Calcula l'energia mitjana en un rang espectral de freqüències."""
        mask = (self.freqs >= low_hz) & (self.freqs <= high_hz)
        if not np.any(mask):
            return 0.0
        return float(np.mean(fft_magnitudes[mask]))

    def _normalize(self, value: float, floor: float, ceil: float, attack: float = 0.1, release: float = 0.01, min_span: float = 1.0
    ) -> tuple[float, float, float]:
        """Actualitza floor/ceil amb attack/release i retorna (valor normalitzat 0-1, floor, ceil)."""
        if value > ceil:
            ceil = ceil * (1 - attack) + value * attack
        else:
            ceil = ceil * (1 - release) + value * release

        if value < floor:
            floor = floor * (1 - attack) + value * attack
        else:
            floor = floor * (1 - release) + value * release

        span = max(ceil - floor, min_span)  # mai normalitzar contra un rang pràcticament nul
        norm = (value - floor) / span if span > 1e-9 else 0.0
        norm = max(0.0, min(1.0, norm))
        return norm, floor, ceil

    def _process_frame(self, audio: np.ndarray) -> None:
        """Processa un bloc d'àudio mono i actualitza els valors normalitzats (bass_t, mid_t, treble_t)."""

        # Transformada Ràpida de Fourier (Temps -> Freqüència), amb finestra de Hann
        fft_mag = np.abs(np.fft.rfft(audio * self.window))

        # Extracció de bandes
        bass = self._band_energy(fft_mag, 20, 250)
        if len(self.bass_history) > 0 and bass > np.mean(self.bass_history) * 1.3 and self.beat_cooldown <= 0:
            with self.lock:
                self.beat_flag = True
            self.beat_cooldown = self.beat_cooldown_frames
        elif self.beat_cooldown > 0:
            self.beat_cooldown -= 1
        self.bass_history.append(bass)

        mid = self._band_energy(fft_mag, 250, 2000)
        treble = self._band_energy(fft_mag, 2000, 8000)

        # Primera lectura real
        if self.bass_floor is None:
            self.bass_floor = self.bass_ceil = bass
            self.mid_floor = self.mid_ceil = mid
            self.treble_floor = self.treble_ceil = treble

        bass_norm, self.bass_floor, self.bass_ceil = self._normalize(bass, self.bass_floor, self.bass_ceil)
        mid_norm, self.mid_floor, self.mid_ceil = self._normalize(mid, self.mid_floor, self.mid_ceil)
        treble_norm, self.treble_floor, self.treble_ceil = self._normalize(treble, self.treble_floor, self.treble_ceil)

        with self.lock:
            self.bass_t, self.mid_t, self.treble_t = bass_norm, mid_norm, treble_norm

    def _read_chunk(self) -> np.ndarray:
        """Llegeix un bloc del stream i el converteix a mono."""
        data = self.stream.read(self.chunk_size, exception_on_overflow=False)
        audio = np.frombuffer(data, dtype=np.float32)
        # Si l'àudio és estèreo/multicanal, el fem mono amb la mitjana dels canals
        if self.channels > 1:
            audio = audio.reshape(-1, self.channels).mean(axis=1)
        return audio

    def _audio_loop(self):
        """Bucle intern per a la captura d'àudio en un fil separat (Thread).

        El loopback WASAPI no entrega dades quan no sona res, i un read() bloquejant
        es quedaria penjat (i close() amb ell). Per això només llegim quan hi ha
        un bloc sencer disponible, i si fa estona que no arriba res processem
        silenci perquè els visuals baixin a zero en lloc de quedar-se congelats.
        """
        silence = np.zeros(self.chunk_size, dtype=np.float32)
        last_data = time.perf_counter()
        while self.running:
            if self.stream.get_read_available() >= self.chunk_size:
                self._process_frame(self._read_chunk())
                last_data = time.perf_counter()
            else:
                now = time.perf_counter()
                if now - last_data > 2 * self.chunk_duration:
                    self._process_frame(silence)
                    last_data = now
                time.sleep(0.005)

    def start(self) -> None:
        """Inicia el fil de captura d'àudio."""
        self.thread = threading.Thread(target=self._audio_loop, daemon=True)
        self.thread.start()

    def get_beat(self) -> bool:
        """Retorna True si hi ha hagut un beat des de l'última crida (i el consumeix)."""
        with self.lock:
            beat = self.beat_flag
            self.beat_flag = False
        return beat

    def get_values(self) -> tuple[float, float, float]:
        """Retorna les energies suavitzades actuals (Graves, Mitjans, Aguts).

        El suavitzat es fa aquí, al ritme del renderer (~60 fps) i en funció del temps
        real transcorregut, perquè el moviment sigui fluid encara que l'àudio
        s'actualitzi a ~21 lectures per segon. Puja ràpid (attack) i baixa més lent (release).
        """
        now = time.perf_counter()
        dt = 0.0 if self._last_get is None else min(now - self._last_get, 0.1)
        self._last_get = now

        k_up = 1.0 - math.exp(-dt / self.attack_time)
        k_down = 1.0 - math.exp(-dt / self.release_time)

        with self.lock:
            targets = (self.bass_t, self.mid_t, self.treble_t)

        smoothed = []
        for current, target in zip((self.bass_s, self.mid_s, self.treble_s), targets):
            k = k_up if target > current else k_down
            smoothed.append(current + (target - current) * k)
        self.bass_s, self.mid_s, self.treble_s = smoothed
        return self.bass_s, self.mid_s, self.treble_s

    def close(self) -> None:
        """Allibera els recursos del sistema d'àudio."""
        self.running = False  # el thread ho veurà a la seva pròxima volta del while i sortirà sol
        if self.thread is not None:
            # Esperem que el fil acabi ABANS de tocar el stream per no tancar l'àudio mentre encara l'està llegint
            self.thread.join(timeout=1.0)
        self.stream.stop_stream()
        self.stream.close()
        self.p.terminate()
