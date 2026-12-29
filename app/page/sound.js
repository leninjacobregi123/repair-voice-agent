/* Every sound except the voice is a plucked string, calculated here. There are no sound files. */
export const audio = new AudioContext();
export const meter = audio.createAnalyser();  // measures whoever is speaking, so the line can follow the voice
meter.fftSize = 1024;

// Mohanam, a raga of five notes that never clash. The 12 keys of the phone are 12 notes of it.
const SCALE = [0, 2, 4, 7, 9], LOWEST = 196;
const pitch = (key) => LOWEST * 2 ** ((SCALE[key % 5] + 12 * Math.floor(key / 5)) / 12);

/** A string: a burst of noise that runs in a loop and gets softer and duller each time (Karplus and Strong, 1983). */
function string(key) {
  const rate = audio.sampleRate, period = Math.floor(rate / pitch(key) - 0.5), length = Math.round(rate * 2.2);
  const buffer = audio.createBuffer(1, length, rate), out = buffer.getChannelData(0);
  let last = 0;
  for (let i = 0; i <= period; i++) last = out[i] = 0.45 * last + 0.55 * (Math.random() * 2 - 1);  // a soft finger, not a pick
  for (let i = period + 1; i < length; i++) out[i] = 0.4988 * (out[i - period] + out[i - period - 1]);
  for (let i = 0; i < length; i++) out[i] *= Math.min(1, i / 60, (length - i) / 4000);
  return { buffer, playbackRate: (pitch(key) * (period + 0.5)) / rate };  // the loop has whole samples; this corrects the pitch
}
const strings = [];

// A little room around the strings.
const out = new GainNode(audio, { gain: 0.5 }), echo = new DelayNode(audio, { delayTime: 0.19 });
const again = new GainNode(audio, { gain: 0.32 }), dull = new BiquadFilterNode(audio, { type: "lowpass", frequency: 1800 });
out.connect(audio.destination);
out.connect(echo).connect(dull).connect(again).connect(echo);
again.connect(audio.destination);

/** Pluck the string of a key, 0 to 11. `after` is in seconds. */
export function pluck(key, loud = 0.5, after = 0) {
  strings[key] ??= string(key);
  const gain = new GainNode(audio, { gain: loud });
  const source = new AudioBufferSourceNode(audio, strings[key]);
  source.connect(gain).connect(out);
  source.start(audio.currentTime + after);
  return gain;
}

/** The ringtone is the customer's own pattern: one note for every key that the line passes. */
let ringing, rung = [];
export function ring(melody, onNote) {
  const BEAT = 0.15, REST = 1.1, notes = melody.slice(0, 16);
  const once = () => {
    rung = notes.map((key, i) => {
      setTimeout(() => ringing && onNote(key), i * BEAT * 1000);
      if (i % 4 === 0) pluck(Math.min(4, key % 5), 0.5, i * BEAT);
      return pluck(key, i % 4 ? 0.5 : 0.8, i * BEAT);
    });
  };
  stopRinging();
  ringing = setInterval(once, (notes.length * BEAT + REST) * 1000);
  once();
}
export function stopRinging() {
  clearInterval(ringing);
  ringing = null;
  for (const gain of rung) gain.gain.setTargetAtTime(0, audio.currentTime, 0.04);
  rung = [];
}

export const chime = {
  answer() { [2, 4, 7].forEach((key, i) => pluck(key, 0.5, i * 0.08)); },
  settled() { [0, 2, 4, 5, 7, 9, 11].forEach((key, i) => pluck(key, 0.6, i * 0.09)); pluck(0, 0.7, 0.66); pluck(5, 0.6, 0.66); },
  open() { [4, 1].forEach((key, i) => pluck(key, 0.5, i * 0.22)); },
};

// ---------- The voice ----------
let source = null, queue = Promise.resolve();

/** Play a WAV file after the ones before it. `onStart` gets its length. Resolves when it has ended or was stopped. */
export function speak(base64, onStart, wanted = () => true) {
  queue = queue.then(async () => {
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    const buffer = await audio.decodeAudioData(bytes.buffer);
    if (!wanted()) return;
    onStart?.(buffer.duration);
    source = new AudioBufferSourceNode(audio, { buffer });
    source.connect(meter);
    source.connect(audio.destination);
    source.start();
    await new Promise((done) => { source.onended = done; });
    source = null;
  });
  return queue;
}
export const stopVoice = () => source?.stop();

/** Loudness from 0 to 1. */
const wave = new Float32Array(meter.fftSize);
export function loudness() {
  meter.getFloatTimeDomainData(wave);
  let sum = 0;
  for (const x of wave) sum += x * x;
  return Math.min(1, Math.sqrt(sum / wave.length) * 6);
}

// ---------- The microphone ----------
const ears = new AudioContext({ sampleRate: 16000 });  // speech recognition works with 16,000 samples a second
let stream = null, microphone = null, monitor = null, recorder = null;

export async function openMicrophone() {
  stream ??= await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  if (!recorder) {
    await ears.audioWorklet.addModule("/page/recorder.js");
    recorder = new AudioWorkletNode(ears, "recorder");
  }
  await ears.resume();
  microphone ??= ears.createMediaStreamSource(stream);
  monitor ??= audio.createMediaStreamSource(stream);
}

/** Pass the customer's voice on in pieces of a tenth of a second, until `stopListening`. */
export function startListening(onSound) {
  recorder.port.onmessage = (event) => onSound(event.data);
  microphone.connect(recorder);
  monitor.connect(meter);
}
export function stopListening() {
  if (!microphone) return;
  recorder.port.onmessage = null;
  microphone.disconnect();
  monitor.disconnect();
}
export function closeMicrophone() {
  stopListening();
  stream?.getTracks().forEach((track) => track.stop());
  stream = microphone = monitor = null;
}
