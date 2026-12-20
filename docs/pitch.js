// Reads the microphone and finds the pitch of a voice (same method as audio.py).
export const MIN_HZ = 60;
export const MAX_HZ = 2500;
const WINDOW_SECONDS = 0.046;
const MIN_CLARITY = 0.8;
const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

export function noteName(hz) {
  const midi = Math.round(69 + 12 * Math.log2(hz / 440));
  return NAMES[midi % 12] + (Math.floor(midi / 12) - 1);
}

// 0 = lowest note, 1 = highest note; logarithmic, the way ears hear.
export function pitchToHeight(hz, low, high) {
  return Math.min(1, Math.max(0, Math.log(hz / low) / Math.log(high / low)));
}

// McLeod Pitch Method: normalised autocorrelation, then the first peak that is
// almost as high as the highest one wins. That prevents octave errors.
export function detectPitch(samples, rate) {
  const n = samples.length;
  let mean = 0;
  for (let i = 0; i < n; i++) mean += samples[i];
  mean /= n;
  const x = new Float32Array(n);
  let energy = 0;
  for (let i = 0; i < n; i++) {
    x[i] = samples[i] - mean;
    energy += x[i] * x[i];
  }
  if (energy < 1e-9) return null;

  const maxLag = Math.min(Math.floor(rate / MIN_HZ) + 2, n - 2);
  const nsdf = new Float32Array(maxLag + 1);
  let norm = 2 * energy;
  for (let lag = 0; lag <= maxLag; lag++) {
    if (lag) norm -= x[lag - 1] ** 2 + x[n - lag] ** 2;
    let sum = 0;
    for (let i = 0, end = n - lag; i < end; i++) sum += x[i] * x[i + lag];
    nsdf[lag] = (2 * sum) / Math.max(norm, 1e-12);
  }

  // Skip the peak around lag 0: start after the first zero crossing.
  let start = nsdf.findIndex((v) => v <= 0);
  if (start < 0) return null;
  start = Math.max(start, Math.floor(rate / MAX_HZ), 1);
  const peaks = [];
  let best = 0;
  for (let i = start; i < maxLag; i++) {
    const a = nsdf[i - 1], b = nsdf[i], c = nsdf[i + 1];
    if (b > 0 && b > a && b >= c) {
      const curve = a - 2 * b + c;
      const shift = curve < 0 ? (0.5 * (a - c)) / curve : 0;
      const height = b - 0.25 * (a - c) * shift;
      peaks.push([i + shift, height]);
      best = Math.max(best, height);
    }
  }
  const peak = peaks.find((p) => p[1] >= 0.9 * best);
  if (!peak || peak[1] < MIN_CLARITY) return null;
  const hz = rate / peak[0];
  return hz >= MIN_HZ && hz <= MAX_HZ ? hz : null;
}

// The majority of the last 3 readings decides: filters out stray values.
export class PitchTracker {
  constructor(rate) {
    this.rate = rate;
    this.recent = [];
  }

  feed(samples, gateDb) {
    let sum = 0;
    for (const v of samples) sum += v * v;
    const level = 20 * Math.log10(Math.max(Math.sqrt(sum / samples.length), 1e-5));
    this.recent.push(level >= gateDb ? detectPitch(samples, this.rate) : null);
    if (this.recent.length > 3) this.recent.shift();
    const voiced = this.recent.filter((h) => h !== null).sort((a, b) => a - b);
    return { hz: voiced.length >= 2 ? voiced[voiced.length >> 1] : null, level };
  }
}

export class Microphone {
  constructor() {
    this.reading = { hz: null, level: -100 };
    this.problem = "";
    this.ready = false;
  }

  // Must be called from a click; browsers require that.
  async open(deviceId = "") {
    this.ready = false;
    this.problem = "";
    if (!navigator.mediaDevices?.getUserMedia) {
      this.problem = "This browser does not give access to the microphone. Open the page over https in Chrome, Edge, Firefox or Safari.";
      return false;
    }
    try {
      this.context ??= new (window.AudioContext || window.webkitAudioContext)();
      this.context.resume();
      // Speech filters off: they treat a long note as noise and remove it.
      const audio = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };
      if (deviceId) audio.deviceId = { ideal: deviceId };
      const stream = await navigator.mediaDevices.getUserMedia({ audio });
      this.stop();
      this.stream = stream;
      this.source = this.context.createMediaStreamSource(stream);
      this.analyser = this.context.createAnalyser();
      this.analyser.fftSize = 4096;
      const mute = this.context.createGain();   // keeps the chain running without sound
      mute.gain.value = 0;
      this.source.connect(this.analyser).connect(mute).connect(this.context.destination);
      this.buffer = new Float32Array(this.analyser.fftSize);
      this.window = Math.floor(this.context.sampleRate * WINDOW_SECONDS);
      this.tracker = new PitchTracker(this.context.sampleRate);
      const track = stream.getAudioTracks()[0];
      this.deviceId = track.getSettings?.().deviceId ?? "";
      track.onended = () => {
        this.ready = false;
        this.problem = "The microphone was disconnected or turned off.";
      };
      this.lastSound = performance.now();
      this.ready = true;
      return true;
    } catch (error) {
      this.problem = {
        NotAllowedError: "The microphone is blocked. Allow it in your browser's site settings and try again.",
        NotFoundError: "No microphone found. Connect one and try again.",
        NotReadableError: "The microphone is in use by another program.",
      }[error.name] ?? `The microphone could not start (${error.name}).`;
      return false;
    }
  }

  stop() {
    this.stream?.getTracks().forEach((t) => { t.onended = null; t.stop(); });
    this.source?.disconnect();
  }

  resume() {
    if (this.context && this.context.state !== "running") this.context.resume();
  }

  async devices() {
    try {
      const all = await navigator.mediaDevices.enumerateDevices();
      return all.filter((d) => d.kind === "audioinput" && d.deviceId);
    } catch {
      return [];
    }
  }

  read(gateDb) {
    if (!this.ready) return (this.reading = { hz: null, level: -100 });
    this.analyser.getFloatTimeDomainData(this.buffer);
    this.reading = this.tracker.feed(this.buffer.subarray(-this.window), gateDb);
    const now = performance.now();
    if (this.reading.level > -99) this.lastSound = now;
    this.problem = now - this.lastSound > 3000
      ? "No sound is coming in. Is the microphone muted?" : "";
    return this.reading;
  }
}
