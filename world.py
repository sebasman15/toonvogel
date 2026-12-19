"""Spelregels: vogel, balken, botsingen en score. Tekent niets."""
import math
import random

WIDTH, HEIGHT = 1280, 720
GROUND = 640
BIRD_X = 300
BIRD_RADIUS = 22
TOP_Y = BIRD_RADIUS + 14
BOTTOM_Y = GROUND - BIRD_RADIUS - 6
PIPE_WIDTH = 92
PIPE_MARGIN = 45            # minimale zichtbare lengte van elke balk
MAX_BIRD_SPEED = 1700
SINK_SPEED = 190
SILENCE_GRACE = 0.18        # korte adempauze voordat de vogel zakt


def height_to_y(height):
    return BOTTOM_Y + (TOP_Y - BOTTOM_Y) * height


class Pipe:
    def __init__(self, position):
        self.position = position    # 0..1, plek van de opening
        self.scored = False


class World:
    def __init__(self, settings, seed=None, first_x=WIDTH + 80):
        self.settings = settings
        self.random = random.Random(seed)
        self.y = self.target_y = (TOP_Y + BOTTOM_Y) / 2
        self.velocity = 0.0
        self.silence = 0.0
        self.distance = 0.0
        self.score = 0
        self.dead = False
        self.first_x = first_x
        self.pipes = [Pipe(0.5)]
        self._fill()

    # --- balken: plek wordt steeds uit de instellingen berekend, dus schuiven
    # aan de regelaars verplaatst ook balken die al in beeld zijn ---
    @property
    def step(self):
        return PIPE_WIDTH + self.settings.spacing

    def pipe_x(self, index):
        return self.first_x + index * self.step

    def _travel(self):
        room = GROUND - 2 * PIPE_MARGIN - self.settings.gap
        return max(0.0, room) * self.settings.variation / 100

    def gap_centre(self, pipe):
        return GROUND / 2 + (pipe.position - 0.5) * self._travel()

    def _fill(self):
        while self.pipe_x(len(self.pipes) - 1) < WIDTH + self.step:
            # Nooit een groter hoogteverschil dan je in de tussentijd kunt zingen.
            reachable = 650 * self.settings.spacing / self.settings.speed
            limit = min(1.0, reachable / max(1.0, self._travel()))
            last = self.pipes[-1].position
            self.pipes.append(Pipe(self.random.uniform(max(0.0, last - limit),
                                                       min(1.0, last + limit))))

    def visible_pipes(self):
        for index, pipe in enumerate(self.pipes):
            x = self.pipe_x(index)
            if -PIPE_WIDTH - 20 < x < WIDTH + 20:
                centre = self.gap_centre(pipe)
                half = self.settings.gap / 2
                yield x, centre - half, centre + half

    def demo_height(self):
        """Hoogte (0..1) waarmee de vogel zelf door de volgende opening vliegt."""
        for index, pipe in enumerate(self.pipes):
            if self.pipe_x(index) + PIPE_WIDTH > BIRD_X - BIRD_RADIUS:
                return (self.gap_centre(pipe) - BOTTOM_Y) / (TOP_Y - BOTTOM_Y)
        return 0.5

    def update(self, dt, height, solid=True):
        """height: 0..1 uit de toonhoogte, of None bij stilte."""
        if self.dead:
            self.velocity += 2200 * dt
            self.y = min(BOTTOM_Y, self.y + self.velocity * dt)
            return
        self._move_bird(dt, height)
        self._move_pipes(dt)
        if solid and self._hits_pipe():
            self.dead = True
            self.velocity = -420.0

    def _move_bird(self, dt, height):
        if height is not None:
            self.silence = 0.0
            self.target_y = height_to_y(height)
        else:
            self.silence += dt
            if self.settings.sink and self.silence > SILENCE_GRACE:
                self.target_y = min(BOTTOM_Y, self.target_y + SINK_SPEED * dt)
        lag = 0.24 - 0.21 * self.settings.response / 100
        move = (self.target_y - self.y) * (1 - math.exp(-dt / lag))
        move = min(MAX_BIRD_SPEED * dt, max(-MAX_BIRD_SPEED * dt, move))
        self.y += move
        self.velocity = move / dt if dt else 0.0

    def _move_pipes(self, dt):
        travelled = self.settings.speed * dt
        self.first_x -= travelled
        self.distance += travelled
        for index, pipe in enumerate(self.pipes):
            if not pipe.scored and self.pipe_x(index) + PIPE_WIDTH < BIRD_X:
                pipe.scored = True
                self.score += 1
        while self.first_x < -PIPE_WIDTH - 20:
            self.pipes.pop(0)
            self.first_x += self.step
            if not self.pipes:
                self.pipes.append(Pipe(0.5))
        self._fill()

    def _hits_pipe(self):
        radius = BIRD_RADIUS - 3    # iets vergevingsgezind
        for x, top, bottom in self.visible_pipes():
            dx = BIRD_X - min(max(BIRD_X, x), x + PIPE_WIDTH)
            if abs(dx) >= radius:
                continue
            reach = math.sqrt(radius * radius - dx * dx)
            if self.y - reach < top or self.y + reach > bottom:
                return True
        return False
