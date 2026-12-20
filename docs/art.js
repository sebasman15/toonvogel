// All drawing: sky, organ pipes, bird and note ruler.
import { noteName } from "./pitch.js?v=2";
import { GROUND, HEIGHT, PIPE_WIDTH, heightToY } from "./world.js?v=2";

const INK = "#2b2430", PAPER = "#fcf4e2", CORAL = "#e85448", BRASS = "#dea442";
const FONT = 'Bahnschrift, "DIN Alternate", "Roboto Condensed", "Avenir Next", system-ui, sans-serif';
const MIN_WIDTH = 560;    // you need to see at least this far ahead

export class Art {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.resize();
  }

  // The playfield is always 720 high; the width follows the screen. On a portrait
  // phone there is room to spare: it becomes sky above and keyboard below.
  // raised: playfield at the top, so a panel at the bottom does not cover the pipes.
  resize(raised = false) {
    const w = innerWidth, h = innerHeight, ratio = Math.min(devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(w * ratio);
    this.canvas.height = Math.round(h * ratio);
    const scale = Math.min(h / HEIGHT, w / MIN_WIDTH);
    this.width = w / scale;
    const spare = h / scale - HEIGHT;
    this.above = raised ? 0 : spare * 0.45;
    this.below = spare - this.above;
    this.scale = scale * ratio;

    const c = this.ctx;
    this.sky = c.createLinearGradient(0, -this.above, 0, GROUND);
    this.sky.addColorStop(0, "#5cacba");
    this.sky.addColorStop(0.55, "#a9cabb");
    this.sky.addColorStop(1, "#fde4b2");
    this.metal = c.createLinearGradient(0, 0, PIPE_WIDTH, 0);
    for (const [at, color] of [[0, "#d39a42"], [0.3, "#f6da90"], [0.55, "#c48830"], [1, "#804e24"]]) {
      this.metal.addColorStop(at, color);
    }
  }

  draw(world, { clock, mouth, reading, low, high, ruler, score }) {
    const c = this.ctx;
    c.setTransform(this.scale, 0, 0, this.scale, 0, this.above * this.scale);
    c.lineJoin = "round";
    c.fillStyle = this.sky;
    c.fillRect(0, -this.above, this.width, GROUND + this.above);
    c.fillStyle = "#fff0cc";
    c.beginPath();
    c.arc(this.width * 0.77, 420, 92, 0, 7);
    c.fill();
    this.hills("#74aaa0", 180, 34, world.distance * 0.12, 0);
    this.hills("#488682", 105, 26, world.distance * 0.3, 2);
    for (const pipe of world.visiblePipes()) this.pipe(pipe);
    this.keyboard(world.distance);
    this.bird(world, clock, mouth);
    if (ruler) this.ruler(low, high, reading.hz);
    if (score) this.score(world.score);
  }

  hills(color, base, size, offset, phase) {
    const c = this.ctx;
    c.fillStyle = color;
    c.beginPath();
    c.moveTo(0, GROUND);
    for (let x = 0; x <= this.width + 12; x += 12) {
      const a = (x + offset) / 200 + phase;
      c.lineTo(x, GROUND - base - size * (Math.sin(a) + 0.6 * Math.sin(a * 1.7 + 1) + 0.3 * Math.sin(a * 3.1)));
    }
    c.lineTo(this.width + 12, GROUND);
    c.fill();
  }

  keyboard(distance) {
    const c = this.ctx, depth = HEIGHT - GROUND + this.below, shift = distance % 80;
    c.fillStyle = INK;
    c.fillRect(0, GROUND, this.width, depth + 1);
    c.fillStyle = PAPER;
    for (let x = -shift; x < this.width; x += 40) c.fillRect(x + 1, GROUND + 10, 38, depth);
    c.fillStyle = INK;
    for (let x = -shift; x < this.width; x += 80) this.box(x + 27, GROUND + 8, 26, 10 + depth * 0.45, 4, INK);
  }

  box(x, y, w, h, r, fill, stroke) {
    const c = this.ctx;
    c.beginPath();
    c.roundRect ? c.roundRect(x, y, w, h, r) : c.rect(x, y, w, h);
    c.fillStyle = fill;
    c.fill();
    if (stroke) {
      c.strokeStyle = INK;
      c.lineWidth = stroke;
      c.stroke();
    }
  }

  pipe({ x, top, bottom }) {
    const c = this.ctx;
    for (const [from, to, edge, dir] of [[-this.above - 5, top, top, -1], [bottom, GROUND, bottom, 1]]) {
      c.save();
      c.beginPath();
      c.rect(x - 10, from, PIPE_WIDTH + 20, to - from);
      c.clip();
      c.translate(x, 0);
      c.fillStyle = this.metal;
      c.strokeStyle = INK;
      c.lineWidth = 3;
      c.fillRect(0, from, PIPE_WIDTH, to - from);
      c.strokeRect(1.5, from - 5, PIPE_WIDTH - 3, to - from + 10);
      // Labium: the 'mouth' of an organ pipe.
      const base = edge + dir * 78, mid = PIPE_WIDTH / 2;
      c.fillStyle = "#b1843e";
      c.beginPath();
      c.moveTo(mid - 24, base);
      c.lineTo(mid + 24, base);
      c.lineTo(mid, base - dir * 40);
      c.fill();
      this.box(mid - 26, Math.min(base, base + dir * 9), 52, 9, 3, INK);
      const ring = dir > 0 ? edge : edge - 24;
      this.box(-5, ring + 1.5, PIPE_WIDTH + 10, 21, 5, BRASS, 3);
      this.box(16, ring + 5, 20, 14, 3, "#ffe296");
      c.restore();
    }
  }

  // The beak opens when you make sound.
  bird(world, clock, mouth) {
    const c = this.ctx;
    const oval = (color, x, y, w, h) => {
      c.fillStyle = color;
      c.beginPath();
      c.ellipse(x + w / 2, y + h / 2, w / 2, h / 2, 0, 0, 7);
      c.fill();
    };
    const poly = (color, ...points) => {
      c.fillStyle = color;
      c.beginPath();
      points.forEach(([x, y]) => c.lineTo(x, y));
      c.fill();
    };
    const tilt = Math.min(world.dead ? 75 : 35, Math.max(-30, world.velocity * 0.06));
    const lift = world.dead ? 0 : Math.sin(clock * (14 + 14 * mouth)) * 13;
    const open = mouth * 14;
    c.save();
    c.translate(world.birdX, world.y);
    c.rotate((tilt * Math.PI) / 180);
    c.translate(-38, -36);
    poly(INK, [18, 30], [1, 24], [6, 36], [1, 46], [18, 42]);
    poly("#af463f", [18, 33], [6, 28], [10, 36], [6, 42], [18, 39]);
    poly(INK, [53, 27 - open * 0.4], [77, 33 - open], [54, 38]);
    poly(INK, [52, 34], [75, 37 + open], [52, 46 + open * 0.5]);
    poly(BRASS, [54, 30 - open * 0.4], [72, 33 - open], [55, 35]);
    poly("#ba8b3e", [54, 38], [70, 37 + open], [54, 43 + open * 0.5]);
    oval(INK, 14, 12, 48, 48);
    oval(CORAL, 17, 15, 42, 42);
    oval("#ffd0aa", 27, 36, 28, 19);
    oval(INK, 41, 19, 17, 17);
    oval("#fff", 43, 21, 13, 13);
    oval(INK, 49, 24, 6, 7);
    poly(INK, [32, 14], [25, 3], [36, 8], [39, 1], [42, 14]);
    poly(INK, [40, 32], [13, 30 + lift], [11, 42 + lift], [34, 46]);
    poly("#b34741", [36, 34], [16, 33 + lift], [15, 39 + lift], [33, 43]);
    c.restore();
  }

  text(label, x, y, size, color, align = "left") {
    const c = this.ctx;
    c.font = `700 ${size}px ${FONT}`;
    c.textAlign = align;
    c.textBaseline = "middle";
    c.fillStyle = color;
    c.fillText(label, x, y);
  }

  // Note ruler on the left: each tick sits at the height of that note.
  ruler(low, high, hz) {
    const c = this.ctx, span = Math.log(high / low);
    const first = Math.ceil(69 + 12 * Math.log2(low / 440));
    const last = Math.floor(69 + 12 * Math.log2(high / 440));
    const stride = Math.max(1, Math.ceil((last - first) / 9));
    for (let midi = first; midi <= last; midi += stride) {
      const tone = 440 * 2 ** ((midi - 69) / 12), y = heightToY(Math.log(tone / low) / span);
      c.fillStyle = INK;
      c.fillRect(0, y - 1, 14, 2);
      this.text(noteName(tone), 20, y + 1, 18, INK);
    }
    if (hz) {
      const y = heightToY(Math.min(1, Math.max(0, Math.log(hz / low) / span)));
      const wide = this.width > 900, right = wide ? 188 : 122;
      c.fillStyle = INK;
      c.beginPath();
      for (const [px, py] of [[58, y], [74, y - 18], [right, y - 18], [right, y + 18], [74, y + 18]]) c.lineTo(px, py);
      c.fill();
      this.text(wide ? `${noteName(hz)}  ${Math.round(hz)} Hz` : noteName(hz), (74 + right) / 2 - 2, y + 1, 18, PAPER, "center");
    }
  }

  score(value) {
    const c = this.ctx, x = this.width / 2, y = 64 - this.above / 2;
    c.lineWidth = 12;
    c.strokeStyle = INK;
    c.font = `700 84px ${FONT}`;
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.strokeText(value, x, y + 3);
    this.text(value, x, y, 84, PAPER, "center");
  }
}
