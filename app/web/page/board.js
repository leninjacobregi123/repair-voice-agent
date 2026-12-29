/* Tomorrow's schedule. Every visit is shown by its customer's pattern: dots until the call, an open line while a
 * human must look at it, and a closed line once the visit is settled. */
import { Drawing, patternOf } from "/page/kolam.js";

export const $ = (id) => document.getElementById(id);
export const make = (tag, className = "", text = "") => Object.assign(document.createElement(tag), { className, textContent: text });
const HOURS = { "09-11": "9 to 11", "11-13": "11 to 1", "14-16": "2 to 4", "16-18": "4 to 6" };
const RICE = "#fbf1de", TURMERIC = "#f4b63f", FAINT = "rgb(251 241 222 / .42)";

/** The state of a visit: [class name, label]. */
function stateOf(visit, human) {
  if (visit.slot_status === "confirmed") return ["settled", "Confirmed"];
  if (visit.status !== "human_review") return ["", "Not called yet"];
  const urgent = human.some((h) => h.customer === visit.name && h.priority === "1-urgent");
  return urgent ? ["held urgent", "Urgent"] : ["held", "On hold"];
}

function emblem(visit, state) {
  const drawing = new Drawing(make("canvas"), 0.5);
  drawing.path = visit ? patternOf(visit.customer_id) : null;
  drawing.resize(7);
  if (visit) {
    drawing.line(0, 1, FAINT, 0.13);
    if (state === "settled") drawing.line(0, 1, RICE, 0.24);
    if (state.startsWith("held")) drawing.line(0, 0.62, TURMERIC, 0.24);
  }
  drawing.dots(visit ? (state ? TURMERIC : RICE) : FAINT, 0.17);
  drawing.canvas.ariaHidden = "true";
  return drawing.canvas;
}

/** Draw the whole board. `chosen` is the visit that the user plays, `pick` is called when they choose another one. */
export function showBoard(board, chosen, pick) {
  const tomorrow = new Date(Date.now() + 864e5);
  $("date").textContent = "Tomorrow, " + tomorrow.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short" });

  const head = make("tr");
  head.append(make("td"), ...board.technicians.map((t) => Object.assign(make("th", "", t.name), { scope: "col" })));
  $("technicians").replaceChildren(head);

  const focused = document.activeElement?.name === "visit";
  $("slots").replaceChildren(...Object.entries(HOURS).map(([slot, hours]) => {
    const row = make("tr");
    row.append(Object.assign(make("th", "", hours), { scope: "row" }), ...board.technicians.map((technician) => {
      const visit = board.visits.find((v) => v.slot === slot && v.technician_id === technician.id);
      const cell = make("td");
      cell.append(visit ? visitCard(visit, stateOf(visit, board.human), chosen, pick) : freeCard());
      return cell;
    }));
    return row;
  }));
  if (focused) document.querySelector("[name=visit]:checked")?.focus();

  const status = { waiting: "Waiting", offered: "Being called", scheduled: "Got a visit", not_scheduled: "No visit" };
  $("waitlist").replaceChildren(...board.waiting.map((w) => {
    const line = make("li", w.status, w.name);
    line.append(make("small", "", `${w.appliance}. ${status[w.status]}`));
    return line;
  }));

  $("human-title").textContent = board.human.length ? `For a human, ${board.human.length}` : "For a human";
  $("human").replaceChildren(...board.human.map((h) => {
    const urgent = h.priority === "1-urgent", line = make("li", urgent ? "urgent" : "", h.customer);
    line.append(make("small", "", h.reason));
    return line;
  }));
  if (!board.human.length) $("human").append(make("li", "none", "Nobody needs a human yet."));
}

function visitCard(visit, [state, label], chosen, pick) {
  const card = make("label", `visit ${state}`), input = make("input"), text = make("span");
  Object.assign(input, { type: "radio", name: "visit", value: visit.id, checked: visit.id === chosen, disabled: visit.do_not_call });
  input.onchange = () => pick(visit.id);
  text.append(make("b", "", visit.name), make("small", "", state ? label : visit.appliance));
  card.dataset.customer = visit.customer_id;
  card.title = [label, visit.appliance, visit.problem, visit.landmark, visit.reason].filter(Boolean).join("\n");
  card.append(input, emblem(visit, state), text);
  return card;
}

function freeCard() {
  const card = make("div", "visit free"), text = make("span");
  text.append(make("small", "", "Free"));
  card.append(emblem(null), text);
  return card;
}
