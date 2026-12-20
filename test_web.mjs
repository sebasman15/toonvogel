// Tests for the web version: node --test
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { PitchTracker, detectPitch, noteName, pitchToHeight } from "./docs/pitch.js";
import { BOTTOM_Y, Calibration, LIMITS, TOP_Y, World, cleanSettings } from "./docs/world.js";

const RATE = 48000;
function seeded(a) {
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function voice(hz, harmonics = [0.5, 1, 0.7, 0.4, 0.3], volume = 0.1, rate = RATE) {
  const random = seeded(1);
  return Float32Array.from({ length: Math.floor(rate * 0.046) }, (_, i) => volume *
    (harmonics.reduce((sum, a, k) => sum + a * Math.sin((2 * Math.PI * hz * (k + 1) * i) / rate + k), 0)
      + 0.04 * (random() - 0.5)));
}

test("pitch is right within a quarter tone", () => {
  for (const rate of [44100, 48000]) {
    for (const harmonics of [[1], undefined]) {
      for (let hz = 75; hz <= 2000; hz *= 1.06) {
        const found = detectPitch(voice(hz, harmonics, 0.1, rate), rate);
        assert.ok(found && Math.abs(1200 * Math.log2(found / hz)) < 50, `${hz} became ${found}`);
      }
    }
  }
});

test("noise, silence and quiet sound do not steer", () => {
  const random = seeded(2);
  assert.equal(detectPitch(new Float32Array(2208), RATE), null);
  for (let i = 0; i < 40; i++) {
    assert.equal(detectPitch(Float32Array.from({ length: 2208 }, () => random() - 0.5), RATE), null);
  }
  const tracker = new PitchTracker(RATE);
  for (let i = 0; i < 4; i++) assert.equal(tracker.feed(voice(220, undefined, 0.0005), -48).hz, null);
  for (let i = 0; i < 2; i++) tracker.feed(voice(220), -48);
  assert.ok(Math.abs(tracker.feed(voice(220), -48).hz - 220) < 3);
});

test("pitch to height", () => {
  assert.equal(pitchToHeight(100, 100, 400), 0);
  assert.ok(Math.abs(pitchToHeight(200, 100, 400) - 0.5) < 1e-9);
  assert.deepEqual([noteName(440), noteName(261.6)], ["A4", "C4"]);
  for (const [height, y] of [[0, BOTTOM_Y], [1, TOP_Y]]) {
    const world = new World(cleanSettings(), 1280);
    for (let i = 0; i < 120; i++) world.update(1 / 60, height);
    assert.ok(Math.abs(world.y - y) < 2);
  }
});

test("defaults are playable, also on a narrow phone", () => {
  for (const width of [560, 1280]) {
    for (let seed = 0; seed < 10; seed++) {
      const world = new World(cleanSettings(), width, { random: seeded(seed) });
      for (let i = 0; i < 3600; i++) world.update(1 / 60, world.demoHeight());
      assert.ok(!world.dead && world.score > 20);
    }
  }
});

test("extreme settings keep gaps on screen", () => {
  for (const spacing of LIMITS.spacing) for (const gap of LIMITS.gap) for (const speed of LIMITS.speed) {
    const world = new World(cleanSettings({ spacing, gap, speed, variation: 100 }), 560, { random: seeded(3) });
    for (let i = 0; i < 1200; i++) {
      world.update(1 / 60, 0.5, false);
      for (const { top, bottom } of world.visiblePipes()) assert.ok(top >= 44 && bottom <= 596);
    }
  }
});

test("wrong note crashes; distance moves visible pipes", () => {
  const world = new World(cleanSettings({ variation: 0 }), 1280);
  for (let i = 0; i < 600; i++) world.update(1 / 60, 1);
  assert.ok(world.dead);
  const before = world.pipeX(1);
  world.settings.spacing += 100;
  assert.equal(world.pipeX(1), before + 100);
});

test("calibration measures low and high, and rejects equal notes", () => {
  const run = (cal, hz) => {
    for (let i = 0; i < 30; i++) cal.update(1 / 60, null);
    let result = null;
    for (let i = 0; i < 92 && !result; i++) result = cal.update(1 / 60, hz);
    return result;
  };
  const good = new Calibration(false);
  assert.equal(run(good, 110), null);
  assert.deepEqual(run(good, 440), [110, 440]);
  const bad = new Calibration(false);
  run(bad, 200);
  assert.equal(run(bad, 200), null);
  assert.ok(bad.message && bad.step === 0);
});

test("broken saved settings are repaired", () => {
  const clean = cleanSettings({ gap: 9999, speed: "fast", best: 3, sink: "yes" });
  assert.deepEqual(clean, cleanSettings({ gap: 400 }));
  assert.deepEqual(cleanSettings(null), cleanSettings("x"));
});

test("all web files use the same version number", () => {
  const read = (name) => readFileSync(new URL(`./docs/${name}`, import.meta.url), "utf8");
  const text = ["index.html", "app.js", "art.js", "pitch.js", "world.js"].map(read).join("\n");
  const links = [...text.matchAll(/(?:from |src=|href=)"((?:\.\/)?[\w-]+\.(?:js|css))(\?v=\d+)?"/g)];
  assert.equal(links.length, 7);
  assert.equal(new Set(links.map((m) => m[2])).size, 1);
  assert.ok(links[0][2]);
});
