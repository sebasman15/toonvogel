// Instellingen en spelregels (zelfde regels als settings.py en world.py). Tekent niets.
export const HEIGHT = 720;
export const GROUND = 640;
export const RADIUS = 22;
export const TOP_Y = RADIUS + 14;
export const BOTTOM_Y = GROUND - RADIUS - 6;
export const PIPE_WIDTH = 92;
const PIPE_MARGIN = 45;
const MAX_BIRD_SPEED = 1700;
const SINK_SPEED = 190;
const SILENCE_GRACE = 0.18;   // korte adempauze voordat de vogel zakt

export const LIMITS = {
  spacing: [140, 700], gap: [120, 400], variation: [0, 100], speed: [100, 420],
  response: [10, 100], sensitivity: [0, 100], low: [60, 2000], high: [75, 2500],
};
export const GAME_DEFAULTS = {
  spacing: 340, gap: 220, variation: 70, speed: 190, response: 65, sensitivity: 50, sink: true,
};
const DEFAULTS = { ...GAME_DEFAULTS, low: 120, high: 420, calibrated: false, microphone: "", best: {} };

export function cleanSettings(data) {
  const result = { ...DEFAULTS, best: {} };
  if (!data || typeof data !== "object") return result;
  for (const [name, fallback] of Object.entries(DEFAULTS)) {
    const value = data[name];
    if (LIMITS[name]) {
      if (Number.isFinite(value)) {
        result[name] = Math.min(LIMITS[name][1], Math.max(LIMITS[name][0], value));
      }
    } else if (name === "best") {
      for (const [key, score] of Object.entries(value ?? {})) {
        if (Number.isInteger(score)) result.best[key] = score;
      }
    } else if (typeof value === typeof fallback) result[name] = value;
  }
  if (result.high < result.low * 1.2) {
    Object.assign(result, { low: DEFAULTS.low, high: DEFAULTS.high, calibrated: false });
  }
  return result;
}

export const gateDb = (s) => -25 - 0.46 * s.sensitivity;
// Records gelden per moeilijkheid: een groter gat is geen eerlijk record.
export const levelKey = (s) => [s.spacing, s.gap, s.variation, s.speed].map(Math.round).join("-");
export const heightToY = (h) => BOTTOM_Y + (TOP_Y - BOTTOM_Y) * h;

export class World {
  constructor(settings, width, { firstX = width + 80, random = Math.random } = {}) {
    Object.assign(this, { settings, width, firstX, random });
    this.y = this.targetY = (TOP_Y + BOTTOM_Y) / 2;
    this.velocity = this.silence = this.distance = this.score = 0;
    this.dead = false;
    this.pipes = [{ position: 0.5, scored: false }];
    this.fill();
  }

  get birdX() { return Math.min(300, Math.max(170, this.width * 0.26)); }
  get step() { return PIPE_WIDTH + this.settings.spacing; }
  // Plek volgt steeds uit de instellingen, dus schuiven verplaatst ook zichtbare balken.
  pipeX(index) { return this.firstX + index * this.step; }
  get travel() {
    return (Math.max(0, GROUND - 2 * PIPE_MARGIN - this.settings.gap) * this.settings.variation) / 100;
  }
  gapCentre(pipe) { return GROUND / 2 + (pipe.position - 0.5) * this.travel; }

  fill() {
    while (this.pipeX(this.pipes.length - 1) < this.width + this.step) {
      // Nooit een groter hoogteverschil dan je in de tussentijd kunt zingen.
      const reachable = (650 * this.settings.spacing) / this.settings.speed;
      const limit = Math.min(1, reachable / Math.max(1, this.travel));
      const last = this.pipes.at(-1).position;
      const low = Math.max(0, last - limit), high = Math.min(1, last + limit);
      this.pipes.push({ position: low + this.random() * (high - low), scored: false });
    }
  }

  visiblePipes() {
    const half = this.settings.gap / 2;
    return this.pipes
      .map((pipe, i) => ({ x: this.pipeX(i), top: this.gapCentre(pipe) - half, bottom: this.gapCentre(pipe) + half }))
      .filter(({ x }) => x > -PIPE_WIDTH - 20 && x < this.width + 20);
  }

  // Hoogte (0..1) waarmee de vogel zelf door de volgende opening vliegt.
  demoHeight() {
    const next = this.pipes.find((_, i) => this.pipeX(i) + PIPE_WIDTH > this.birdX - RADIUS);
    return next ? (this.gapCentre(next) - BOTTOM_Y) / (TOP_Y - BOTTOM_Y) : 0.5;
  }

  // height: 0..1 uit de toonhoogte, of null bij stilte.
  update(dt, height, solid = true) {
    if (this.dead) {
      this.velocity += 2200 * dt;
      this.y = Math.min(BOTTOM_Y, this.y + this.velocity * dt);
      return;
    }
    this.moveBird(dt, height);
    this.movePipes(dt);
    if (solid && this.hitsPipe()) {
      this.dead = true;
      this.velocity = -420;
    }
  }

  moveBird(dt, height) {
    if (height !== null) {
      this.silence = 0;
      this.targetY = heightToY(height);
    } else {
      this.silence += dt;
      if (this.settings.sink && this.silence > SILENCE_GRACE) {
        this.targetY = Math.min(BOTTOM_Y, this.targetY + SINK_SPEED * dt);
      }
    }
    const lag = 0.24 - (0.21 * this.settings.response) / 100;
    const limit = MAX_BIRD_SPEED * dt;
    const move = Math.min(limit, Math.max(-limit, (this.targetY - this.y) * (1 - Math.exp(-dt / lag))));
    this.y += move;
    this.velocity = dt ? move / dt : 0;
  }

  movePipes(dt) {
    this.firstX -= this.settings.speed * dt;
    this.distance += this.settings.speed * dt;
    this.pipes.forEach((pipe, i) => {
      if (!pipe.scored && this.pipeX(i) + PIPE_WIDTH < this.birdX) {
        pipe.scored = true;
        this.score++;
      }
    });
    this.fill();
    while (this.firstX < -PIPE_WIDTH - 20) {
      this.pipes.shift();
      this.firstX += this.step;
    }
    this.fill();
  }

  hitsPipe() {
    const r = RADIUS - 3;   // iets vergevingsgezind
    return this.visiblePipes().some(({ x, top, bottom }) => {
      const dx = this.birdX - Math.min(Math.max(this.birdX, x), x + PIPE_WIDTH);
      if (Math.abs(dx) >= r) return false;
      const reach = Math.sqrt(r * r - dx * dx);
      return this.y - reach < top || this.y + reach > bottom;
    });
  }
}

// Gaat af als je een toon even aanhoudt. Vereist eerst een korte stilte.
export class VoiceHold {
  silence = 0;
  progress = 0;
  armed = false;

  update(dt, voiced) {
    if (voiced) {
      this.silence = 0;
      if (this.armed) this.progress += dt / 0.8;
    } else {
      this.silence += dt;
      this.armed ||= this.silence > 0.35;
      this.progress = Math.max(0, this.progress - 3 * dt);
    }
    return this.progress >= 1;
  }
}

// Meet eerst je laagste en dan je hoogste comfortabele toon.
export class Calibration {
  constructor(thenPlay) {
    this.thenPlay = thenPlay;
    this.message = "";
    this.step = 0;
    this.next();
  }

  next() {
    this.samples = [];
    this.collected = this.silence = 0;
    this.armed = false;
  }

  get progress() { return Math.min(1, this.collected / 1.5); }

  // Geeft [laag, hoog] terug zodra de meting klaar is.
  update(dt, hz) {
    if (hz === null) {
      this.silence += dt;
      this.armed ||= this.silence > 0.4;
      return null;
    }
    this.silence = 0;
    if (!this.armed) return null;
    this.samples.push(hz);
    this.collected += dt;
    if (this.collected < 1.5) return null;
    const median = this.samples.sort((a, b) => a - b)[this.samples.length >> 1];
    if (this.step === 0) {
      this.low = median;
      this.message = "";
      this.step = 1;
    } else if (median < this.low * 1.35) {
      this.message = "Die tonen lagen te dicht bij elkaar. Probeer het nog eens.";
      this.step = 0;
    } else return [this.low, median];
    this.next();
    return null;
  }
}
