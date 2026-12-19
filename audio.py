"""Microfoon uitlezen en de toonhoogte van een stem bepalen."""
import math
import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

MIN_HZ = 60.0
MAX_HZ = 2500.0
WINDOW_SECONDS = 0.046
BLOCK_SECONDS = 0.011
MIN_CLARITY = 0.80
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def note_name(hz):
    midi = round(69 + 12 * math.log2(hz / 440.0))
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def pitch_to_height(hz, low_hz, high_hz):
    """0.0 = laagste toon, 1.0 = hoogste toon. Logaritmisch, zoals je oor hoort."""
    position = math.log(hz / low_hz) / math.log(high_hz / low_hz)
    return min(1.0, max(0.0, position))


def detect_pitch(samples, rate):
    """Geeft (hz, helderheid). hz is None als er geen duidelijke toon is.

    McLeod Pitch Method: genormaliseerde autocorrelatie, waarna de eerste piek
    wint die bijna zo hoog is als de hoogste. Dat voorkomt octaaffouten.
    """
    x = np.asarray(samples, dtype=np.float64)
    x = x - x.mean()
    n = len(x)
    energy = float(np.dot(x, x))
    if energy < 1e-9:
        return None, 0.0

    size = 1 << (2 * n - 1).bit_length()
    spectrum = np.fft.rfft(x, size)
    max_lag = min(int(rate / MIN_HZ) + 2, n - 2)
    corr = np.fft.irfft(spectrum * np.conj(spectrum), size)[: max_lag + 1]

    cumulative = np.concatenate(([0.0], np.cumsum(x * x)))
    lags = np.arange(max_lag + 1)
    norm = cumulative[n - lags] + (energy - cumulative[lags])
    nsdf = 2.0 * corr / np.maximum(norm, 1e-12)

    # De piek rond lag 0 overslaan: begin pas na de eerste nuldoorgang.
    below = np.flatnonzero(nsdf <= 0)
    if len(below) == 0:
        return None, 0.0
    start = max(int(below[0]), int(rate / MAX_HZ), 1)
    mid = nsdf[start:-1]
    peaks = start + np.flatnonzero(
        (mid > nsdf[start - 1:-2]) & (mid >= nsdf[start + 1:]) & (mid > 0)
    )
    if len(peaks) == 0:
        return None, 0.0

    # Parabool door elke piek voor nauwkeurigheid tussen de samples in.
    left, centre, right = nsdf[peaks - 1], nsdf[peaks], nsdf[peaks + 1]
    curve = left - 2 * centre + right
    shift = np.where(curve < 0, 0.5 * (left - right) / np.minimum(curve, -1e-12), 0.0)
    heights = centre - 0.25 * (left - right) * shift

    chosen = int(np.flatnonzero(heights >= 0.9 * heights.max())[0])
    clarity = float(min(1.0, heights[chosen]))
    hz = float(rate / (peaks[chosen] + shift[chosen]))
    if clarity < MIN_CLARITY or not MIN_HZ <= hz <= MAX_HZ:
        return None, clarity
    return hz, clarity


@dataclass(frozen=True)
class Reading:
    hz: float | None = None   # None = stil of geen duidelijke toon
    level_db: float = -100.0


class PitchTracker:
    """Zet losse audioblokken om in een stabiele toonhoogte."""

    def __init__(self, rate, gate_db):
        self.rate = rate
        self.gate_db = gate_db
        self.buffer = np.zeros(int(rate * WINDOW_SECONDS))
        self.recent = deque(maxlen=3)

    def feed(self, block):
        block = np.asarray(block, dtype=np.float64)[-len(self.buffer):]
        self.buffer = np.concatenate((self.buffer[len(block):], block))
        rms = float(np.sqrt(np.mean(self.buffer ** 2)))
        level = 20 * math.log10(max(rms, 1e-5))
        hz = detect_pitch(self.buffer, self.rate)[0] if level >= self.gate_db else None
        self.recent.append(hz)
        voiced = sorted(h for h in self.recent if h is not None)
        # Meerderheid van de laatste 3 metingen beslist: filtert losse uitschieters.
        if len(voiced) >= 2:
            return Reading(voiced[len(voiced) // 2], level)
        return Reading(None, level)


class Microphone:
    """Houdt een invoerstream open en bewaart steeds de laatste meting."""

    def __init__(self, device_name="", gate_db=-48.0):
        self.device_name = device_name
        self.gate_db = gate_db
        self.error = ""
        self.active_name = ""
        self._stream = None
        self._lock = threading.Lock()
        self._reading = Reading()
        self._last_block = 0.0
        self._last_sound = 0.0
        self.open()

    @staticmethod
    def _api():
        import sounddevice as sd
        apis = sd.query_hostapis()
        wasapi = next((a for a in apis if "WASAPI" in a["name"]
                       and a["default_input_device"] >= 0), None)
        return wasapi or apis[sd.default.hostapi]

    def device_names(self):
        try:
            import sounddevice as sd
            return [sd.query_devices(i)["name"] for i in self._api()["devices"]
                    if sd.query_devices(i)["max_input_channels"] > 0]
        except Exception:
            return []

    def open(self, rescan=False):
        self.close()
        self.error = ""
        self.active_name = ""
        self._reading = Reading()
        try:
            import sounddevice as sd
            if rescan:  # PortAudio ziet nieuw ingeplugde microfoons pas na herstart
                sd._terminate()
                sd._initialize()
            api = self._api()
            candidates = [i for i in api["devices"]
                          if sd.query_devices(i)["max_input_channels"] > 0
                          and sd.query_devices(i)["name"] == self.device_name]
            if api["default_input_device"] >= 0:
                candidates.append(api["default_input_device"])
            if sd.default.device[0] >= 0:
                candidates.append(sd.default.device[0])
            if not candidates:
                self.error = "Geen microfoon gevonden."
                return
            failure = None
            for index in candidates:
                try:
                    self._start(sd, index)
                    return
                except Exception as exc:
                    failure = exc
            self.error = f"Microfoon kon niet openen: {failure}"
        except Exception as exc:
            self.error = f"Audiofout: {exc}"

    def _start(self, sd, index):
        info = sd.query_devices(index)
        rate = int(info["default_samplerate"])
        tracker = PitchTracker(rate, self.gate_db)

        def callback(indata, frames, _time, _status):
            mono = indata.mean(axis=1)
            tracker.gate_db = self.gate_db
            reading = tracker.feed(mono)
            now = time.monotonic()
            with self._lock:
                self._reading = reading
                self._last_block = now
                if np.any(mono):
                    self._last_sound = now

        stream = sd.InputStream(
            device=index, samplerate=rate, channels=min(2, info["max_input_channels"]),
            blocksize=int(rate * BLOCK_SECONDS), latency="low", callback=callback)
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self._stream = stream
        self._last_block = self._last_sound = time.monotonic()
        self.active_name = info["name"]

    def close(self):
        if self._stream is not None:
            try:
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def read(self):
        with self._lock:
            if time.monotonic() - self._last_block > 0.5:
                return Reading()
            return self._reading

    def problem(self):
        """Melding voor de speler, of een lege string als alles werkt."""
        if self.error:
            return self.error
        now = time.monotonic()
        with self._lock:
            if now - self._last_block > 1.5:
                return "De microfoon geeft geen signaal meer."
            if now - self._last_sound > 3.0:
                return "Microfoon is gedempt of geblokkeerd (Windows > Privacy > Microfoon)."
        return ""
