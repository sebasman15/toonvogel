"""Instellingen met grenzen, opgeslagen in settings.json."""
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

PATH = Path(__file__).with_name("settings.json")

# naam: (minimum, maximum)
LIMITS = {
    "spacing": (140, 700),      # vrije ruimte tussen twee balken, px
    "gap": (120, 400),          # verticale opening in een balk, px
    "variation": (0, 100),      # hoeveel de openingen in hoogte verschillen, %
    "speed": (100, 420),        # px per seconde
    "response": (10, 100),      # hoe direct de vogel je toon volgt, %
    "sensitivity": (0, 100),    # microfoongevoeligheid, %
    "low_hz": (60, 2000),
    "high_hz": (75, 2500),
}


@dataclass
class Settings:
    spacing: float = 340
    gap: float = 220
    variation: float = 70
    speed: float = 190
    response: float = 65
    sensitivity: float = 50
    sink: bool = True           # zakken bij stilte (anders blijven zweven)
    low_hz: float = 120
    high_hz: float = 420
    calibrated: bool = False
    microphone: str = ""
    best: dict = field(default_factory=dict)

    @property
    def gate_db(self):
        return -25 - 0.46 * self.sensitivity    # 0% = -25 dB, 100% = -71 dB

    @property
    def level_key(self):
        """Records gelden per moeilijkheid: een groter gat is geen eerlijk record."""
        return "-".join(str(round(v)) for v in
                        (self.spacing, self.gap, self.variation, self.speed))

    def reset_game(self):
        default = Settings()
        for name in ("spacing", "gap", "variation", "speed", "response",
                     "sensitivity", "sink"):
            setattr(self, name, getattr(default, name))

    def save(self, path=PATH):
        try:
            path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"Instellingen niet opgeslagen: {exc}")

    @classmethod
    def load(cls, path=PATH):
        result = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return result
        if not isinstance(data, dict):
            return result
        for name, default in asdict(result).items():
            value = data.get(name, default)
            if name in LIMITS:
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    low, high = LIMITS[name]
                    setattr(result, name, min(high, max(low, value)))
            elif name == "best":
                if isinstance(value, dict):
                    result.best = {k: v for k, v in value.items() if isinstance(v, int)}
            elif type(value) is type(default):
                setattr(result, name, value)
        if result.high_hz < result.low_hz * 1.2:
            result.low_hz, result.high_hz = cls.low_hz, cls.high_hz
            result.calibrated = False
        return result
