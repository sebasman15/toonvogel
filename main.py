"""Toonvogel: een Flappy Bird-achtig spel dat je met je stem bestuurt.

Hoge toon = vogel hoog, lage toon = vogel laag.
"""
import pygame

from art import BRASS, CORAL, INK, MUTED, PAPER, TEAL, Art, mix
from audio import MAX_HZ, MIN_HZ, Microphone, note_name, pitch_to_height
from settings import LIMITS, Settings
from world import GROUND, HEIGHT, WIDTH, World

TITLE = "Toonvogel"
HOLD_SECONDS = 0.8
PANEL = pygame.Rect(722, 14, 544, 692)


class VoiceHold:
    """Gaat af als je een toon even aanhoudt. Vereist eerst een korte stilte."""

    def __init__(self):
        self.silence = 0.0
        self.progress = 0.0
        self.armed = False

    def update(self, dt, voiced):
        if voiced:
            self.silence = 0.0
            if self.armed:
                self.progress += dt / HOLD_SECONDS
        else:
            self.silence += dt
            self.armed = self.armed or self.silence > 0.35
            self.progress = max(0.0, self.progress - 3 * dt)
        return self.progress >= 1


class Calibration:
    """Meet eerst je laagste en dan je hoogste comfortabele toon."""
    NEEDED = 1.5

    def __init__(self, then_play):
        self.then_play = then_play
        self.message = ""
        self.restart()

    def restart(self):
        self.step = 0
        self.low_hz = 0.0
        self._next()

    def _next(self):
        self.samples = []
        self.collected = 0.0
        self.silence = 0.0
        self.armed = False

    def update(self, dt, hz):
        """Geeft (laag, hoog) terug zodra de meting klaar is."""
        if hz is None:
            self.silence += dt
            self.armed = self.armed or self.silence > 0.4
            return None
        self.silence = 0.0
        if not self.armed:
            return None
        self.samples.append(hz)
        self.collected += dt
        if self.collected < self.NEEDED:
            return None
        median = sorted(self.samples)[len(self.samples) // 2]
        if self.step == 0:
            self.low_hz = median
            self.message = ""
            self.step = 1
            self._next()
            return None
        if median < self.low_hz * 1.35:
            self.message = "Die tonen lagen te dicht bij elkaar. Probeer het nog eens."
            self.restart()
            return None
        return self.low_hz, median


class App:
    SLIDERS = (
        ("spacing", "Afstand tussen balken", "{:.0f} px"),
        ("gap", "Opening in de balk", "{:.0f} px"),
        ("variation", "Hoogteverschil openingen", "{:.0f}%"),
        ("speed", "Snelheid", "{:.0f} px/s"),
        ("response", "Reactie van de vogel", "{:.0f}%"),
        ("sensitivity", "Microfoongevoeligheid", "{:.0f}%"),
    )

    def __init__(self, screen, settings=None, microphone=None, persist=True):
        self.screen = screen
        self.persist = persist
        self.settings = settings or Settings.load()
        self.mic = microphone or Microphone(self.settings.microphone, self.settings.gate_db)
        self.art = Art()
        self.text = self.art.fonts.draw
        self.clock = 0.0
        self.running = True
        self.buttons = []
        self.drag = None
        self.mouth = 0.0
        self.new_best = False
        self.calibration = None
        self.devices = []
        self.reading = self.mic.read()
        self.go("menu")

    # --- schermen wisselen ---
    def go(self, state):
        self.state = state
        self.state_time = 0.0
        self.hold = VoiceHold()
        self.drag = None
        if state in ("menu", "settings"):
            self.world = World(self.settings, first_x=520)
        if state == "settings":
            self.devices = self.mic.device_names()

    def start(self):
        if not self.settings.calibrated:
            self.calibrate(then_play=True)
            return
        self.world = World(self.settings)
        self.new_best = False
        self.go("play")

    def calibrate(self, then_play=False):
        self.calibration = Calibration(then_play)
        self.go("calibrate")

    def skip_calibration(self):
        self.settings.calibrated = True
        self.after_calibration()

    def after_calibration(self):
        self.save()
        if self.calibration.then_play:
            self.start()
        else:
            self.go("settings")

    def save(self):
        if self.persist:
            self.settings.save()

    def leave_settings(self):
        self.save()
        self.go("menu")

    def retry_microphone(self):
        self.mic.open(rescan=True)
        self.devices = self.mic.device_names()

    def next_microphone(self):
        if not self.devices:
            self.retry_microphone()
            return
        current = self.mic.active_name
        index = self.devices.index(current) if current in self.devices else -1
        self.settings.microphone = self.devices[(index + 1) % len(self.devices)]
        self.mic.device_name = self.settings.microphone
        self.mic.open()

    def toggle_sink(self):
        self.settings.sink = not self.settings.sink

    def quit(self):
        self.running = False

    # --- invoer ---
    def handle(self, event):
        if event.type == pygame.QUIT:
            self.quit()
        elif event.type == pygame.KEYDOWN:
            self._key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, action in self.buttons:
                if rect.collidepoint(event.pos):
                    action()
                    return
            if self.state == "settings":
                for name, track in self._tracks():
                    if track.inflate(24, 30).collidepoint(event.pos):
                        self.drag = name
                        self._slide(event.pos[0])
        elif event.type == pygame.MOUSEMOTION and self.drag:
            self._slide(event.pos[0])
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.drag:
            self.drag = None
            self.save()
        elif event.type == pygame.WINDOWFOCUSLOST and self.state == "play":
            self.go("paused")

    def _key(self, key):
        if key == pygame.K_F11:
            pygame.display.toggle_fullscreen()
        elif key == pygame.K_ESCAPE:
            if self.state == "menu":
                self.quit()
            elif self.state == "settings":
                self.leave_settings()
            elif self.state == "play":
                self.go("paused")
            else:
                self.go("menu")
        elif key in (pygame.K_SPACE, pygame.K_RETURN):
            if self.state == "paused":
                self.go("play")
            elif self.state in ("menu", "over"):
                self.start()

    def _tracks(self):
        for row, (name, _, _) in enumerate(self.SLIDERS):
            yield name, pygame.Rect(PANEL.x + 34, PANEL.y + 112 + row * 62, 476, 8)

    def _slide(self, mouse_x):
        track = dict(self._tracks())[self.drag]
        low, high = LIMITS[self.drag]
        t = min(1.0, max(0.0, (mouse_x - track.x) / track.width))
        step = 10 if high - low > 250 else 5
        setattr(self.settings, self.drag, round((low + t * (high - low)) / step) * step)

    # --- spelverloop ---
    def update(self, dt):
        self.clock += dt
        self.state_time += dt
        self.mic.gate_db = self.settings.gate_db
        self.reading = self.mic.read()
        hz = self.reading.hz
        self.mouth += ((1.0 if hz else 0.0) - self.mouth) * min(1, dt * 18)
        height = None
        if hz:
            height = pitch_to_height(hz, self.settings.low_hz, self.settings.high_hz)

        if self.state == "play":
            self.world.update(dt, height)
            if self.world.dead:
                self._finish()
        elif self.state == "over":
            self.world.update(dt, None)
            if self.state_time > 0.8 and self.hold.update(dt, bool(hz)):
                self.start()
        elif self.state == "paused":
            if self.hold.update(dt, bool(hz)):
                self.go("play")
        elif self.state in ("menu", "settings"):
            # Voorbeeldvlucht: zing je, dan bestuur je; anders vliegt hij zelf.
            demo = self.world.demo_height() if height is None else height
            self.world.update(dt, demo, solid=False)
            if self.state == "menu" and self.hold.update(dt, bool(hz)):
                self.start()
        elif self.state == "calibrate":
            result = self.calibration.update(dt, hz)
            if result:
                self.settings.low_hz = max(MIN_HZ, result[0])
                self.settings.high_hz = min(MAX_HZ, result[1])
                self.settings.calibrated = True
                self.after_calibration()

    def _finish(self):
        key = self.settings.level_key
        self.new_best = self.world.score > self.settings.best.get(key, 0)
        if self.new_best:
            self.settings.best[key] = self.world.score
            self.save()
        self.go("over")

    # --- tekenen ---
    def draw(self):
        self.buttons = []
        self._draw_world()
        getattr(self, f"_draw_{self.state}")()
        problem = self.mic.problem()
        if problem:
            self._draw_problem(problem)

    def _draw_world(self):
        s, world = self.screen, self.world
        self.art.background(s, world.distance)
        for x, top, bottom in world.visible_pipes():
            self.art.pipe(s, x, top, bottom)
        self.art.foreground(s, world.distance)
        self.art.bird(s, world.y, world.velocity, self.clock, self.mouth, dead=world.dead)
        if self.state != "calibrate":
            self.art.pitch_ruler(s, self.settings.low_hz, self.settings.high_hz, self.reading)

    def _panel(self, rect):
        pygame.draw.rect(self.screen, INK, rect.move(0, 6), border_radius=18)
        pygame.draw.rect(self.screen, PAPER, rect, border_radius=18)
        pygame.draw.rect(self.screen, INK, rect, 3, border_radius=18)

    def _button(self, rect, label, action, primary=False, progress=0.0, size=22):
        rect = pygame.Rect(rect)
        hover = rect.collidepoint(pygame.mouse.get_pos())
        color = CORAL if primary else (236, 222, 192)
        if hover:
            color = mix(color, (255, 255, 255), 0.25)
        pygame.draw.rect(self.screen, color, rect, border_radius=12)
        if progress > 0:
            old = self.screen.get_clip()
            self.screen.set_clip(pygame.Rect(rect.x, rect.y,
                                             round(rect.width * min(1, progress)), rect.height))
            pygame.draw.rect(self.screen, BRASS, rect, border_radius=12)
            self.screen.set_clip(old)
        pygame.draw.rect(self.screen, INK, rect, 3, border_radius=12)
        self.text(self.screen, label, size, INK, rect.center, "center")
        self.buttons.append((rect, action))

    def _draw_menu(self):
        card = pygame.Rect(0, 0, 520, 440)
        card.center = (WIDTH // 2 + 110, GROUND // 2)
        self._panel(card)
        cx = card.centerx
        self.text(self.screen, TITLE, 68, INK, (cx, card.y + 68), "center")
        self.text(self.screen, "Zing hoog om te stijgen, laag om te dalen.", 22, MUTED,
                  (cx, card.y + 124), "center", False)
        self._button((card.x + 60, card.y + 164, 400, 70), "Houd een toon aan om te starten",
                     self.start, True, self.hold.progress)
        self._button((card.x + 60, card.y + 250, 400, 54), "Instellingen",
                     lambda: self.go("settings"))
        self._button((card.x + 60, card.y + 320, 400, 54), "Stem kalibreren", self.calibrate)
        best = self.settings.best.get(self.settings.level_key, 0)
        self.text(self.screen, f"Record met deze instellingen: {best}", 18, MUTED,
                  (cx, card.bottom - 32), "center", False)

    def _draw_score(self):
        label = str(self.world.score)
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (0, 6)):
            self.text(self.screen, label, 84, INK, (WIDTH // 2 + dx, 64 + dy), "center")
        self.text(self.screen, label, 84, PAPER, (WIDTH // 2, 64), "center")

    def _draw_play(self):
        self._draw_score()

    def _draw_paused(self):
        self._draw_score()
        self._message_card("Pauze", "", "Houd een toon aan om door te gaan",
                           lambda: self.go("play"))

    def _draw_over(self):
        if self.state_time < 0.6:
            self._draw_score()
            return
        best = self.settings.best.get(self.settings.level_key, 0)
        detail = "Nieuw record!" if self.new_best else f"Record: {best}"
        self._message_card(f"Score: {self.world.score}", detail,
                           "Houd een toon aan voor nog een keer", self.start)

    def _message_card(self, title, detail, action_label, action):
        card = pygame.Rect(0, 0, 520, 320)
        card.center = (WIDTH // 2, GROUND // 2)
        self._panel(card)
        self.text(self.screen, title, 56, INK, (card.centerx, card.y + 62), "center")
        self.text(self.screen, detail, 24, CORAL if self.new_best else MUTED,
                  (card.centerx, card.y + 112), "center")
        self._button((card.x + 50, card.y + 146, 420, 70), action_label, action, True,
                     self.hold.progress)
        self._button((card.x + 50, card.y + 234, 420, 52), "Menu", lambda: self.go("menu"))

    def _draw_settings(self):
        s = self.screen
        self._panel(PANEL)
        left = PANEL.x + 34
        self.text(s, "Instellingen", 36, INK, (left, PANEL.y + 20))
        self._button((PANEL.right - 144, PANEL.y + 20, 110, 42), "Klaar",
                     self.leave_settings, True, size=20)
        tracks = dict(self._tracks())
        for name, label, unit in self.SLIDERS:
            track = tracks[name]
            value = getattr(self.settings, name)
            low, high = LIMITS[name]
            t = (value - low) / (high - low)
            self.text(s, label, 19, INK, (track.x, track.y - 31))
            self.text(s, unit.format(value), 19, TEAL, (track.right, track.y - 31), "topright")
            pygame.draw.rect(s, (222, 206, 174), track, border_radius=4)
            pygame.draw.rect(s, TEAL, (track.x, track.y, round(track.width * t), track.height),
                             border_radius=4)
            knob = (track.x + round(track.width * t), track.centery)
            pygame.draw.circle(s, INK, knob, 12)
            pygame.draw.circle(s, CORAL if self.drag == name else PAPER, knob, 8)

        y = PANEL.y + 452
        self._level_meter(left, y)
        sink = "Zakken" if self.settings.sink else "Blijven zweven"
        self._button((left, y + 48, 476, 40), f"Bij stilte: {sink}", self.toggle_sink, size=18)
        name = self.mic.active_name or "geen"
        name = name if len(name) < 38 else name[:36] + "…"
        self._button((left, y + 96, 476, 40), f"Microfoon: {name}", self.next_microphone, size=18)
        self._button((left, y + 144, 290, 40),
                     f"Kalibreren ({note_name(self.settings.low_hz)} tot "
                     f"{note_name(self.settings.high_hz)})", self.calibrate, size=18)
        self._button((left + 302, y + 144, 174, 40), "Standaard", self._reset, size=18)

    def _reset(self):
        self.settings.reset_game()
        self.save()

    def _level_meter(self, x, y, width=476):
        """Volumebalk; het streepje is de drempel waarboven je gehoord wordt."""
        s = self.screen

        def place(db):
            return round(width * min(1, max(0, (db + 80) / 75)))

        loud = self.reading.level_db >= self.settings.gate_db
        pygame.draw.rect(s, (222, 206, 174), (x, y, width, 12), border_radius=6)
        level = place(self.reading.level_db)
        if level:
            pygame.draw.rect(s, TEAL if loud else MUTED, (x, y, level, 12), border_radius=6)
        pygame.draw.rect(s, CORAL, (x + place(self.settings.gate_db) - 2, y - 5, 4, 22))
        hint = "Toon herkend" if self.reading.hz else (
            "Geluid, maar geen duidelijke toon" if loud else "Stil (onder de rode drempel)")
        self.text(s, hint, 16, MUTED, (x, y + 18), bold=False)

    def _draw_calibrate(self):
        cal = self.calibration
        card = pygame.Rect(0, 0, 700, 450)
        card.center = (WIDTH // 2, GROUND // 2 + 20)
        self._panel(card)
        cx, s = card.centerx, self.screen
        self.text(s, f"Stem kalibreren, stap {cal.step + 1} van 2", 20, MUTED,
                  (cx, card.y + 40), "center")
        title = ("Zing je laagste prettige toon", "Zing je hoogste prettige toon")[cal.step]
        self.text(s, title, 38, INK, (cx, card.y + 88), "center")
        hz = self.reading.hz
        self.text(s, f"{note_name(hz)}  {hz:.0f} Hz" if hz else "...", 60, CORAL,
                  (cx, card.y + 172), "center")
        bar = pygame.Rect(card.x + 112, card.y + 224, 476, 24)
        pygame.draw.rect(s, (222, 206, 174), bar, border_radius=12)
        done = round(bar.width * min(1, cal.collected / cal.NEEDED))
        if done:
            pygame.draw.rect(s, BRASS, (bar.x, bar.y, done, bar.height), border_radius=12)
        pygame.draw.rect(s, INK, bar, 3, border_radius=12)
        hint = cal.message or ("Houd de toon aan tot de balk vol is." if cal.armed
                               else "Wees even stil...")
        self.text(s, hint, 20, CORAL if cal.message else INK, (cx, card.y + 274), "center")
        self._level_meter(bar.x, card.y + 308)
        self._button((card.x + 112, card.y + 372, 230, 48), "Overslaan",
                     self.skip_calibration, size=19)
        self._button((card.x + 358, card.y + 372, 230, 48), "Menu",
                     lambda: self.go("menu"), size=19)

    def _draw_problem(self, message):
        width = min(1180, self.art.fonts.get(18).size(message)[0] + 230)
        bar = pygame.Rect(0, 0, width, 56)
        bar.midbottom = (WIDTH // 2, HEIGHT - 10)
        pygame.draw.rect(self.screen, INK, bar, border_radius=12)
        old = self.screen.get_clip()
        self.screen.set_clip(pygame.Rect(bar.x, bar.y, bar.width - 186, bar.height))
        self.text(self.screen, message, 18, PAPER, (bar.x + 20, bar.centery), "midleft")
        self.screen.set_clip(old)
        self._button((bar.right - 176, bar.y + 8, 166, 40), "Opnieuw zoeken",
                     self.retry_microphone, True, size=17)


def main():
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption(TITLE)
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.RESIZABLE, vsync=1)
    app = App(screen)
    timer = pygame.time.Clock()
    try:
        while app.running:
            dt = min(timer.tick(60) / 1000, 1 / 30)
            for event in pygame.event.get():
                app.handle(event)
            app.update(dt)
            app.draw()
            pygame.display.flip()
    finally:
        app.save()
        app.mic.close()
        pygame.quit()


if __name__ == "__main__":
    main()
