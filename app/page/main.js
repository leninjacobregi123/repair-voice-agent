/* The customer's phone in the browser. web.py rings it, sends the agent's voice and receives keys and sound. */
import { $, make, showBoard } from "/page/board.js";
import { COLS, Drawing, melody, patternOf } from "/page/kolam.js";
import { audio, chime, closeMicrophone, loudness, openMicrophone, pluck, ring, speak, startListening, stopListening,
         stopRinging, stopVoice } from "/page/sound.js";

const RICE = "#fbf1de", TURMERIC = "#f4b63f";
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- State ----------
let board = { visits: [], technicians: [], waiting: [], human: [] }, cases = [], languages = {};
let ready = false, running = false;
let visit = 2;              // the customer that the user plays
let call = null;            // the call in progress: { language, turn, customer, keys, answered }
let callOver = true;        // the next ring starts a new conversation
let test = null;            // the test case in progress: { number, visit, steps, expected }
let cues = [];              // what is still to be said or pressed in it
const chosen = (name) => document.querySelector(`[name=${name}]:checked`)?.value;

// ---------- Connection to web.py ----------
const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
const send = (type, data = {}) => socket.readyState === 1 && socket.send(JSON.stringify({ type, ...data }));
socket.onmessage = (event) => { const m = JSON.parse(event.data); on[m.type](m); };
socket.onclose = () => {
  ready = false;
  endCall();
  on.done();
  showError("The app has stopped. Start it again, then reload this page.");
};

const on = {
  hello(m) {
    cases = m.cases;
    languages = m.languages;
    showCases();
    showLanguages();
  },
  ready(m) { ready = true; $("device").textContent = m.text; showForm(); },
  board(m) {
    const first = !board.visits.length;
    board = m;
    showBoard(board, visit, pickVisit);
    if (first) chooseLanguage();
    showForm();
  },
  greeting(m) { speak(m.audio, () => swell($("greeting"))); },
  ring(m) {
    if (callOver) $("log").replaceChildren();
    callOver = false;
    call = { language: m.language, turn: m.turn, customer: m.customer, keys: [] };
    showStage("calling");
    addLine("note now", make("p", "", `${m.name}’s phone rings`));
    begin(m.customer);
    show("ringing", "Repair service is calling");
    $("answer").focus();
    showCue();
    ring(melody(kolam.path), (key) => glow(key));
  },
  missed() {
    nextCue();
    addNote(call?.declined ? "You declined the call" : "The phone rang, nobody answered");
    endCall(call?.declined ? "Call declined" : "Missed call");
  },
  say(m) {
    if (!call) return;
    call.turn = m.turn;
    speak(m.audio, (seconds) => {
      call.keys = m.keys;
      show("talking", say("speaking"), "agent");
      addSpeech("agent", m.text, m.english, seconds);
    }, () => call).then(() => call?.turn === m.turn && send("spoken", { turn: m.turn }));
  },
  listen(m) {
    if (!call) return;
    call.turn = m.turn;
    show("talking", say("listening"), "customer");
    startListening((sound) => socket.send(sound));
  },
  heard(m) {
    stopListening();
    if (!call) return;
    show("talking", say("thinking"));
    if (m.text) nextCue();
    if (m.text) addSpeech("customer", m.text).title = `Heard on this device in ${m.seconds} s`;
    else addNote(m.text === "" ? "A voice, but no clear words" : "You said nothing");
  },
  hangup() { endCall("Call ended"); },
  step: showStep,
  error(m) { showError(m.text); },
  done() {
    running = false;
    test = null;
    cues = [];
    showCue();
    closeMicrophone();
    $("stop").hidden = true;
    show($("log").children.length ? "over" : "idle");
  },
};

// ---------- The kolam: 12 keys and one line that the voices draw ----------
const kolam = new Drawing($("floor")), ghost = new Drawing($("ghost"));
let part = 0;               // how much of the line is drawn, from 0 to 1
let speaker = null;         // "agent" or "customer" while that voice draws

for (const [i, key] of [..."123456789*0#"].entries()) {
  const button = make("button", "", key);
  button.append(make("small"));
  button.style.setProperty("--column", i % COLS);
  button.style.setProperty("--row", Math.floor(i / COLS));
  button.onclick = () => {
    audio.resume();
    pluck(i, 0.7);
    glow(i);
    if (call?.answered) press(key);
  };
  button.onpointerenter = (event) => {  // before a call the dots are an instrument
    if (call || audio.state !== "running" || event.pointerType === "touch") return;
    pluck(i, 0.25);
    glow(i);
  };
  $("keys").append(button);
}

function glow(key) {
  if (!calm) $("keys").children[key].animate([{ "--glow": 1 }, { "--glow": 0 }], { duration: 700, easing: "ease-out" });
}

/** Show a customer's pattern faintly, as a preview. */
function preview(customer) {
  kolam.use(patternOf(customer));
  ghost.use(kolam.path);
  part = 0;
  run(calm ? 1 : 900, (from, to) => ghost.powder(from, to, RICE, 0.85));
}

/** Sweep the floor for a new call. */
function begin(customer) {
  cancelAnimationFrame(frame);
  kolam.use(patternOf(customer));
  ghost.clear();
  part = 0;
}

/** Draw from the beginning to the end within `ms`, in steps. */
let frame = 0;
function run(ms, draw, start = 0) {
  cancelAnimationFrame(frame);
  return new Promise((done) => {
    const began = performance.now();
    let last = start;
    const step = (now) => {
      const t = Math.min(1, (now - began) / ms), next = start + (1 - start) * (t < 0.5 ? 2 * t * t : 1 - 2 * (1 - t) ** 2);
      draw(last, next);
      last = next;
      if (t < 1) frame = requestAnimationFrame(step); else done();
    };
    frame = requestAnimationFrame(step);
  });
}

/** While somebody speaks, the line grows. The louder the voice, the more flour falls. It never closes by itself. */
function followVoice() {
  let last = performance.now();
  const LIMIT = 0.94, SECONDS = 24;
  const step = (now) => {
    if (!call?.answered) { $("hand").hidden = true; return; }
    const level = speaker ? loudness() : 0, time = Math.min(0.1, (now - last) / 1000);
    last = now;
    $("timer").textContent = minutes(Date.now() - call.answered);
    if (level > 0.03) {
      const next = part + (LIMIT - part) * (1 - Math.exp((-time * (0.5 + 1.6 * level)) / SECONDS));
      kolam.powder(part, next, speaker === "agent" ? RICE : TURMERIC, 0.75 + level * 1.1);
      part = next;
    }
    const [x, y] = kolam.at(part), scale = kolam.canvas.width / kolam.canvas.clientWidth;
    $("hand").hidden = false;
    $("hand").dataset.who = speaker ?? "";
    $("hand").style.transform = `translate(${x / scale}px, ${y / scale}px) scale(${1 + level * 1.6})`;
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/** The decision is made. A settled call closes its line and moves to the schedule, any other call stays open. */
async function finish(customer, settled) {
  if (!settled) { chime.open(); return; }
  let key = -1;
  await run(calm ? 1 : 1300, (from, to) => {
    kolam.powder(from, to, RICE, 1);
    const now = kolam.path[Math.floor(to * kolam.path.length) % kolam.path.length].key;
    if (now !== key) glow(key = now);
  }, part);
  part = 1;
  chime.settled();
  const target = document.querySelector(`[data-customer="${customer}"] canvas`)?.getBoundingClientRect();
  if (!target || calm) return;
  const from = kolam.canvas.getBoundingClientRect(), copy = make("canvas", "flying");
  Object.assign(copy, { width: kolam.canvas.width, height: kolam.canvas.height });
  copy.getContext("2d").drawImage(kolam.canvas, 0, 0);
  Object.assign(copy.style, { left: `${from.x}px`, top: `${from.y}px`, width: `${from.width}px`, height: `${from.height}px` });
  document.body.append(copy);
  const move = `translate(${target.x - from.x}px, ${target.y - from.y}px) scale(${target.width / from.width}, ${target.height / from.height})`;
  await copy.animate([{ transform: "none" }, { transform: move, opacity: 0.6 }],
                     { duration: 900, delay: 250, easing: "cubic-bezier(.6,0,.2,1)" }).finished;
  copy.remove();
}

function measure() {
  const box = $("kolam").getBoundingClientRect();
  const unit = Math.max(26, Math.min(box.width / 7.6, box.height / 10.3));
  $("kolam").style.setProperty("--unit", `${unit}px`);
  kolam.resize(unit);
  ghost.resize(unit);
}
new ResizeObserver(measure).observe($("kolam"));

// ---------- What the user sees ----------
const say = (key) => languages[call?.language]?.screen[key] ?? "";
const inOwnWords = (reply, code) => Object.assign(make("q", "", languages[code].cases[reply] ?? reply), { lang: code, dir: "auto" });
const minutes = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

function show(view, text = "", who = null) {
  document.body.dataset.view = view;
  speaker = who;
  $("state").textContent = text;
  fit($("state"), 21);
  if (view !== "talking") $("timer").textContent = "";
  for (const button of $("keys").children) button.disabled = view === "talking" && !who;
  for (const [i, button] of [...$("keys").children].entries()) {
    button.lastChild.textContent = (view === "talking" && call?.keys[i]) || "";
    button.toggleAttribute("data-choice", Boolean(button.lastChild.textContent));
  }
  showForm();
}

const small = (text) => Object.assign(make("small", "", text), { lang: "en", dir: "ltr" });

function addLine(className, ...content) {
  const line = make("li", className);
  line.append(...content);
  $("log").append(line);
  $("log").scrollTop = $("log").scrollHeight;
  return line;
}
const addNote = (text) => addLine("note", text);

/** The latest sentence is the large one. Its words light up while the voice speaks them, for `seconds`. */
function addSpeech(who, text, english = "", seconds = 0) {
  let before = 0;
  const words = text.split(/(\s+)/).map((word) => {
    const span = make("span", "", word);
    if (seconds) span.style.animationDelay = `${(before / text.length) * seconds * 0.96}s`;
    before += word.length;
    return span;
  });
  document.querySelector("#log .now")?.classList.remove("now");
  const sentence = make("p");
  Object.assign(sentence, { lang: call?.language ?? "en", dir: "auto" });
  sentence.append(...words);
  const line = addLine(`${who} now${seconds ? " spoken" : ""}`, sentence);
  if (english && english !== text) line.append(small(english));
  $("log").scrollTop = $("log").scrollHeight;
  return line;
}

/** The English version arrives a moment after the customer's own words. */
function translate(english) {
  document.querySelector("#log .customer.now")?.append(small(english));
  $("log").scrollTop = $("log").scrollHeight;
}

/** What the user has to do in a test case: null = do not answer, a digit = press it, anything else = say it. */
function instruction(step, code, line) {
  if (step === null) line.append("Do not answer");
  else if (/^\d$/.test(step)) line.append(`Press ${step}`);
  else line.append("Say ", inOwnWords(step, code));
  return line;
}
function showCue() {
  $("cue").hidden = !cues.length;
  $("cue").replaceChildren();
  if (cues.length) instruction(cues[0], chosen("language"), $("cue"));
}
function nextCue() {
  cues = cues.slice(1);
  showCue();
}

function showStage(name) {
  for (const stage of $("stages").children) stage.ariaCurrent = stage.dataset.stage === name ? "step" : null;
}

/** What an agent has just done. */
function showStep({ node, json, answered, english, decision }) {
  if (["check_details", "understand"].includes(node)) showStage("details");
  if (english) translate(english);
  if (json) {
    const found = Object.entries(json).filter(([, value]) => value !== "none" && value !== false);
    addLine("json", ...found.map(([name, value]) => {
      const pair = make("span");
      pair.append(make("i", "", name.replace("_en", "")), String(value));
      return pair;
    }));
  } else if (node === "answer_question") {
    addNote(answered ? "Answer read from the FAQ" : "Not in the FAQ, so a human will answer");
  } else if (decision) {
    const title = { keep: "The visit goes ahead", hold: "Slot held, nobody is sent yet", release: "Slot freed" }[decision.action];
    addSpeech("decision", title).append(small(decision.reason));
    showStage("decision");
    if (test) showTestResult(decision);
    callOver = true;
    finish(decision.customer_id, decision.visit_status !== "human_review" && !(decision.human && decision.action === "release"));
  }
}

/** Compare the decision with the one that the test case expects. */
function showTestResult(decision) {
  const [outcome, action, human] = test.expected;
  const passed = decision.outcome === outcome && decision.action === action && decision.human === human;
  addNote(passed ? `Test case ${test.number} passed` : `Test case ${test.number} failed. Expected ${outcome}, ${action}`);
  document.querySelectorAll("#cases label")[test.number - 1].classList.toggle("passed", passed);
}

function showError(text) {
  $("error").textContent = text;
  $("error").hidden = !text;
}

// ---------- Making and ending calls ----------
$("call").onclick = async () => {
  audio.resume();  // browsers allow sound only after a click
  showError("");
  running = true;
  showForm();
  try {
    await openMicrophone();
  } catch (error) {
    running = false;
    showForm();
    showError(`No microphone (${error.name}). Check that one is connected and that this page may use it.`);
    return;
  }
  const mode = chosen("mode"), request = { visits: [visit], language: chosen("language"), waiting: $("waiting").checked };
  if (mode === "case") {
    test = cases[chosen("case")];
    cues = test.steps;
    Object.assign(request, { visits: [test.visit], waiting: false, fresh: true });
  } else if (mode === "day") {
    Object.assign(request, { visits: board.visits.filter((v) => v.source === "booked").map((v) => v.id),
                             language: null, waiting: true, fresh: true });
  }
  $("log").replaceChildren();
  $("stop").hidden = !request.waiting;
  $("stop").disabled = false;
  send("start", request);
};
$("answer").onclick = () => {
  audio.resume();
  stopRinging();
  chime.answer();
  send("answer", { turn: call.turn });
  call.answered = Date.now();
  show("talking");
  followVoice();
};
$("decline").onclick = () => { stopRinging(); call.declined = true; send("decline", { turn: call.turn }); };
$("hangup").onclick = () => { send("hangup"); endCall("Call ended"); };
$("stop").onclick = () => { send("stop"); $("stop").disabled = true; };
$("reset").onclick = () => { startOver(); send("reset"); };
$("again").onclick = startOver;

function startOver() {
  $("log").replaceChildren();
  show("idle");
  preview(customerOf(chosen("mode") === "case" ? cases[chosen("case")].visit : visit));
}

function press(key) {
  if (!speaker) return;  // the agents are thinking
  stopListening();
  const choice = [...$("keys").children].find((button) => button.firstChild.textContent === key).lastChild.textContent;
  addNote(`You pressed ${key}${choice && `, ${choice}`}`);
  nextCue();
  send("key", { turn: call.turn, key });
  call.turn = null;  // the agent's current sentence no longer needs an answer
  stopVoice();
  show("talking", say("thinking"));
}
document.onkeydown = (event) => {
  if (!call?.answered || event.ctrlKey || event.repeat) return;
  [...$("keys").children].find((button) => button.firstChild.textContent === event.key && !button.disabled)?.click();
};

function endCall(text = "") {
  if (text && call?.answered) text += `, ${minutes(Date.now() - call.answered)}`;
  call = null;
  stopRinging();
  stopListening();
  stopVoice();
  show(running ? "between" : "over", text);
}

// ---------- The form ----------
const customerOf = (id) => board.visits.find((v) => v.id === id)?.customer_id ?? id;

function pickVisit(id) {
  audio.resume();
  visit = id;
  chooseLanguage();
  send("greet", { language: chosen("language") });
  startOver();
}

function showForm() {
  const mode = chosen("mode"), idle = document.body.dataset.view === "idle" && !running;
  const current = board.visits.find((v) => v.id === visit);
  document.body.dataset.mode = mode;
  $("before").hidden = !idle;
  $("talk").hidden = idle;
  if (current) {
    const hours = { "09-11": "9 to 11", "11-13": "11 to 1", "14-16": "2 to 4", "16-18": "4 to 6" }[current.slot];
    $("persona").replaceChildren("You are ", make("b", "", current.name), hours ? `. A technician is booked for your ${current.appliance} tomorrow, ${hours}.` : `. Your ${current.appliance} has no visit tomorrow.`);
  }
  for (const input of document.querySelectorAll("header input, #before input, [name=visit]")) {
    input.disabled = running || (input.name === "visit" && Boolean(board.visits.find((v) => v.id === Number(input.value))?.do_not_call))
      || (input.name === "language" && !languages[input.value].installed);
  }
  $("call").disabled = !ready || running || (mode === "customer" && (!current?.slot || current.do_not_call));
  $("reset").disabled = !ready || running;
}

/** All languages in their own script. Choosing one plucks a string and lets its voice say hello. */
function showLanguages() {
  $("tongues").replaceChildren(...Object.entries(languages).map(([code, language], i) => {
    const label = make("label"), input = Object.assign(make("input"), { type: "radio", name: "language", value: code });
    input.onchange = () => {
      audio.resume();
      pluck(i % 12, 0.35);
      greet(code);
      send("greet", { language: code });
    };
    label.append(input, Object.assign(make("span", "", language.name), { lang: code }));
    label.title = language.installed ? language.english : `${language.english} is not downloaded`;
    label.onpointerenter = (event) => { if (event.pointerType === "mouse" && audio.state === "running" && !input.disabled) pluck(i % 12, 0.18); };
    return label;
  }));
  chooseLanguage();
}

/** Every customer is booked in a language. The user may still pick another one. */
function chooseLanguage(code = board.visits.find((v) => v.id === visit)?.language) {
  const input = document.querySelector(`[name=language][value=${code}]`);
  if (!input) return;
  input.checked = true;
  greet(code);
}

function greet(code) {
  Object.assign($("greeting"), { textContent: languages[code].greeting, lang: code, dir: "auto" });
  fitGreeting();
  for (const [i, steps] of document.querySelectorAll("#cases ol").entries()) {
    steps.replaceChildren(...cases[i].steps.map((step) => instruction(step, code, make("li"))));
  }
}

/** Make the text as large as its box allows, whatever its script, but not larger than `most` pixels. */
function fit(element, most) {
  element.style.fontSize = `${most}px`;
  const range = document.createRange();
  range.selectNodeContents(element);
  const width = range.getBoundingClientRect().width;
  if (width > element.clientWidth - 6) element.style.fontSize = `${(most * (element.clientWidth - 6)) / width}px`;
}
function fitGreeting() {
  const tall = $("greeting").lang === "ur" ? 0.5 : 1;  // Urdu letters need more height than others of the same size
  fit($("greeting"), tall * Math.min(230, innerHeight * (innerWidth > 700 ? 0.24 : 0.13)));
}
new ResizeObserver(fitGreeting).observe($("words"));

/** The letters get heavier with the voice that speaks them. */
function swell(word) {
  if (calm) return;
  const until = performance.now() + 2500;
  const step = (now) => {
    word.style.fontWeight = Math.round(300 + 480 * loudness());
    if (now < until && !call) requestAnimationFrame(step); else word.style.fontWeight = "";
  };
  requestAnimationFrame(step);
}

function showCases() {
  $("cases").append(...cases.map((c, i) => {
    const label = make("label"), input = Object.assign(make("input"), { type: "radio", name: "case", value: i, checked: i === 0 });
    input.onchange = startOver;
    const text = make("span");
    text.append(make("b", "", c.title), make("ol"));
    label.append(input, make("i", "", c.number), text);
    return label;
  }));
}

for (const input of document.querySelectorAll("[name=mode]")) {
  input.onchange = () => {
    chooseLanguage(input.value === "case" ? "en" : undefined);
    startOver();
  };
}
document.fonts.addEventListener("loadingdone", fitGreeting);  // the letters of a new script have arrived
measure();
preview(visit);
