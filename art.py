"""Alle tekeningen: lucht, orgelpijpen, vogel en toonladder."""
import math
import random

import pygame

from audio import note_name
from world import BIRD_X, GROUND, HEIGHT, PIPE_WIDTH, WIDTH, height_to_y

INK = (43, 36, 48)
PAPER = (252, 244, 226)
CORAL = (232, 84, 72)
BRASS = (222, 164, 66)
TEAL = (30, 104, 116)
MUTED = (122, 110, 112)
KEY = (255, 0, 255)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


class Fonts:
    def __init__(self):
        self.cache = {}

    def get(self, size, bold=True):
        if (size, bold) not in self.cache:
            self.cache[size, bold] = pygame.font.SysFont(
                "bahnschrift,segoeui,dejavusans,arial", size, bold=bold)
        return self.cache[size, bold]

    def draw(self, surface, text, size, color, pos, anchor="topleft", bold=True):
        image = self.get(size, bold).render(text, True, color)
        rect = image.get_rect(**{anchor: pos})
        surface.blit(image, rect)
        return rect


class Art:
    def __init__(self):
        self.fonts = Fonts()
        self.sky = self._make_sky()
        self.hills = [self._make_hills((116, 170, 160), 150, 70, 3),
                      self._make_hills((72, 134, 130), 90, 48, 8)]
        self.ground = self._make_ground()
        self.pipe_body = self._make_pipe_body()
        self.birds = {}

    # --- achtergrond ---
    def _make_sky(self):
        surface = pygame.Surface((WIDTH, HEIGHT)).convert()
        for y in range(GROUND):
            t = y / GROUND
            pygame.draw.line(surface, mix((92, 172, 186), (253, 228, 178), t ** 1.2),
                             (0, y), (WIDTH, y))
        pygame.draw.circle(surface, (255, 240, 204), (985, 420), 92)
        return surface

    def _make_hills(self, color, base, height, seed):
        surface = pygame.Surface((WIDTH, base + height)).convert()
        surface.fill(KEY)
        surface.set_colorkey(KEY)
        rng = random.Random(seed)
        waves = [(k, rng.uniform(0, 6.28), 1 / k) for k in (2, 3, 5)]
        points = [(0, base + height)]
        for x in range(0, WIDTH + 8, 8):    # hele golven, dus naadloos herhaalbaar
            a = x / WIDTH * math.tau
            wave = sum(math.sin(a * k + p) * w for k, p, w in waves)
            points.append((x, height * 0.6 - wave * height * 0.5))
        points.append((WIDTH, base + height))
        pygame.draw.polygon(surface, color, points)
        return surface

    def _make_ground(self):
        surface = pygame.Surface((WIDTH + 80, HEIGHT - GROUND)).convert()
        surface.fill((58, 84, 78))
        # Grond als een klavier: witte en zwarte toetsen.
        for i, x in enumerate(range(0, WIDTH + 80, 40)):
            pygame.draw.rect(surface, PAPER, (x + 1, 10, 38, 80), border_radius=4)
        for x in range(0, WIDTH + 80, 80):
            pygame.draw.rect(surface, INK, (x + 27, 10, 26, 40), border_radius=3)
        pygame.draw.rect(surface, INK, (0, 0, WIDTH + 80, 10))
        return surface

    def background(self, surface, distance):
        surface.blit(self.sky, (0, 0))
        for layer, parallax in zip(self.hills, (0.12, 0.3)):
            offset = int(distance * parallax) % WIDTH
            y = GROUND - layer.get_height()
            surface.blit(layer, (-offset, y))
            surface.blit(layer, (WIDTH - offset, y))

    def foreground(self, surface, distance):
        surface.blit(self.ground, (-(int(distance) % 80), GROUND))

    # --- orgelpijpen ---
    def _make_pipe_body(self):
        surface = pygame.Surface((PIPE_WIDTH, GROUND)).convert()
        for x in range(PIPE_WIDTH):
            t = x / (PIPE_WIDTH - 1)
            light = math.exp(-((t - 0.3) / 0.2) ** 2)
            base = mix((196, 136, 48), (128, 78, 36), max(0, t - 0.35) / 0.65)
            pygame.draw.line(surface, mix(base, (255, 232, 160), light * 0.85),
                             (x, 0), (x, GROUND))
        pygame.draw.rect(surface, INK, (0, 0, 3, GROUND))
        pygame.draw.rect(surface, INK, (PIPE_WIDTH - 3, 0, 3, GROUND))
        return surface

    def _pipe_end(self, surface, x, y, direction):
        """Ring en labium (de 'mond' van een orgelpijp). direction: 1 omlaag, -1 omhoog."""
        ring = pygame.Rect(x - 6, y if direction > 0 else y - 24, PIPE_WIDTH + 12, 24)
        pygame.draw.rect(surface, BRASS, ring, border_radius=5)
        pygame.draw.rect(surface, (255, 226, 150), (ring.x + 22, ring.y + 4, 20, 16),
                         border_radius=3)
        pygame.draw.rect(surface, INK, ring, 3, border_radius=5)
        cx, base = x + PIPE_WIDTH // 2, y + direction * 78
        pygame.draw.polygon(surface, mix(BRASS, INK, 0.25), [
            (cx - 24, base), (cx + 24, base), (cx, base - direction * 40)])
        pygame.draw.rect(surface, INK, (cx - 26, min(base, base + direction * 9), 52, 9),
                         border_radius=3)

    def pipe(self, surface, x, top, bottom):
        x, top, bottom = round(x), round(top), round(bottom)
        old_clip = surface.get_clip()
        surface.set_clip(old_clip.clip(pygame.Rect(0, 0, WIDTH, top)))
        surface.blit(self.pipe_body, (x, 0))
        self._pipe_end(surface, x, top, -1)
        surface.set_clip(old_clip.clip(pygame.Rect(0, bottom, WIDTH, GROUND - bottom)))
        surface.blit(self.pipe_body, (x, bottom))
        self._pipe_end(surface, x, bottom, 1)
        surface.set_clip(old_clip)

    # --- vogel: snavel gaat open als je geluid maakt ---
    def _make_bird(self, wing, mouth):
        s = 4
        big = pygame.Surface((80 * s, 72 * s), pygame.SRCALPHA)

        def oval(color, x, y, w, h):
            pygame.draw.ellipse(big, color, (x * s, y * s, w * s, h * s))

        def poly(color, points):
            pygame.draw.polygon(big, color, [(x * s, y * s) for x, y in points])

        poly(INK, [(18, 30), (1, 24), (6, 36), (1, 46), (18, 42)])
        poly(mix(CORAL, INK, 0.3), [(18, 33), (6, 28), (10, 36), (6, 42), (18, 39)])
        open_by = mouth * 5
        poly(INK, [(53, 27 - open_by), (77, 33 - open_by * 1.6), (54, 38)])
        poly(INK, [(52, 34), (75, 37 + open_by * 1.6), (52, 46 + open_by)])
        poly(BRASS, [(54, 30 - open_by), (72, 33 - open_by * 1.6), (55, 35)])
        poly(mix(BRASS, INK, 0.2), [(54, 38), (70, 37 + open_by * 1.6), (54, 43 + open_by)])
        oval(INK, 14, 12, 48, 48)
        oval(CORAL, 17, 15, 42, 42)
        oval((255, 208, 170), 27, 36, 28, 19)
        oval(INK, 41, 19, 17, 17)
        oval((255, 255, 255), 43, 21, 13, 13)
        oval(INK, 49, 24, 6, 7)
        poly(INK, [(32, 14), (25, 3), (36, 8), (39, 1), (42, 14)])
        lift = (-13, 0, 12)[wing]
        poly(INK, [(40, 32), (13, 30 + lift), (11, 42 + lift), (34, 46)])
        poly(mix(CORAL, INK, 0.28), [(36, 34), (16, 33 + lift), (15, 39 + lift), (33, 43)])
        return pygame.transform.smoothscale(big, (80, 72))

    def bird(self, surface, y, velocity, clock, mouth=0.0, x=BIRD_X, dead=False):
        wing = 1 if dead else (0, 1, 2, 1)[int(clock * (9 + 10 * mouth)) % 4]
        key = wing, min(3, int(mouth * 3.99))
        if key not in self.birds:
            self.birds[key] = self._make_bird(wing, key[1])
        angle = max(-75 if dead else -35, min(30, -velocity * 0.06))
        image = pygame.transform.rotozoom(self.birds[key], angle, 1)
        surface.blit(image, image.get_rect(center=(x, round(y))))

    # --- toonladder links: elke lijn ligt op de hoogte van die toon ---
    def pitch_ruler(self, surface, low_hz, high_hz, reading):
        low = math.ceil(69 + 12 * math.log2(low_hz / 440))
        high = math.floor(69 + 12 * math.log2(high_hz / 440))
        stride = max(1, math.ceil((high - low) / 9))
        for midi in range(low, high + 1, stride):
            hz = 440 * 2 ** ((midi - 69) / 12)
            y = round(height_to_y(math.log(hz / low_hz) / math.log(high_hz / low_hz)))
            pygame.draw.line(surface, INK, (0, y), (14, y), 2)
            self.fonts.draw(surface, note_name(hz), 17, INK, (20, y), "midleft")
        if reading.hz:
            height = math.log(reading.hz / low_hz) / math.log(high_hz / low_hz)
            y = round(height_to_y(min(1, max(0, height))))
            pygame.draw.polygon(surface, INK, [(58, y), (74, y - 18), (184, y - 18),
                                               (184, y + 18), (74, y + 18)])
            self.fonts.draw(surface, f"{note_name(reading.hz)}  {reading.hz:.0f} Hz", 17,
                            PAPER, (126, y), "center")
