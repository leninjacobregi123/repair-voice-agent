/* The kolam: one unbroken line around the 12 keys of a phone.
 *
 * In South India a kolam is drawn with rice flour at the door to welcome a visitor. Its line runs diagonally
 * between the dots and turns back at the border, like a ball on a billiard table. It also turns back at mirrors
 * placed between two dots. Different mirrors give different patterns, so every customer gets their own.
 */
export const COLS = 3, ROWS = 4;
const STEPS = 4 * COLS * ROWS;  // a single line that passes every dot on all four sides has this many steps

/** Follow the line until it is back at its start. Each step is a quarter turn around one dot. */
function follow(mirrors) {
  const points = [];
  let x = 0, y = 1, dx = 1, dy = 1;
  do {
    points.push({ x, y, dx, dy, mirror: mirrorAt(mirrors, x, y) });
    x += dx; y += dy;
    const mirror = mirrorAt(mirrors, x, y);
    if (mirror === "|") dx = -dx;
    if (mirror === "-") dy = -dy;
  } while (!(x === 0 && y === 1 && dy === 1));
  return points;
}

function mirrorAt(mirrors, x, y) {
  if (x === 0 || x === 2 * COLS) return "|";
  if (y === 0 || y === 2 * ROWS) return "-";
  return mirrors[`${Math.min(x, 2 * COLS - x)},${Math.min(y, 2 * ROWS - y)}`];  // the same on all four sides
}

/** All symmetric patterns that are one single line. */
function singleLines() {
  const places = ["2,1", "2,3", "1,2", "1,4", "3,2", "3,4"], found = [];
  for (let n = 0; n < 3 ** places.length; n++) {
    const mirrors = Object.fromEntries(places.map((place, i) => [place, " |-"[Math.floor(n / 3 ** i) % 3]]));
    const points = follow(mirrors);
    if (points.length === STEPS) found.push({ n, mirrors, points });
  }
  return found;
}
export const PATTERNS = singleLines();

/** A smooth curve through the points, as many small dots with a position, a direction and the key they pass. */
export function curve(points, detail = 14) {
  const GAP = 0.26, BULGE = 0.12, path = [];  // two lines at one mirror keep a gap; the border bulges out a little
  const place = ({ x, y, dx, dy, mirror }) => {
    const wall = x === 0 || x === 2 * COLS || y === 0 || y === 2 * ROWS, shift = wall ? -BULGE : GAP;
    if (mirror === "|") return { x: x + dx * shift, y, tx: 0, ty: dy };
    if (mirror === "-") return { x, y: y + dy * shift, tx: dx, ty: 0 };
    return { x, y, tx: dx * Math.SQRT1_2, ty: dy * Math.SQRT1_2 };
  };
  points.forEach((point, k) => {
    const a = place(point), b = place(points[(k + 1) % points.length]);
    const key = Math.floor((point.x + point.dx / 2) / 2) + COLS * Math.floor((point.y + point.dy / 2) / 2);
    const h = 0.42 * Math.hypot(b.x - a.x, b.y - a.y);
    for (let i = 0; i < detail; i++) {
      const t = i / detail, u = 1 - t;
      const mix = (p, q, r, s) => u * u * u * p + 3 * u * u * t * q + 3 * u * t * t * r + t * t * t * s;
      path.push({ x: mix(a.x, a.x + h * a.tx, b.x - h * b.tx, b.x), y: mix(a.y, a.y + h * a.ty, b.y - h * b.ty, b.y), key });
    }
  });
  return path;
}

/** The keys in the order in which the line passes them: the melody of this pattern. */
export function melody(path) {
  return path.map((spot) => spot.key).filter((key, i, keys) => key !== keys[i - 1]);
}

/** Hand-picked patterns that are easy to tell apart, one per customer. */
const CHOSEN = [65, 16, 92, 254, 68, 142, 258, 96, 149, 304, 89, 313, 151, 14];
export const patternOf = (customer) => curve(PATTERNS.find((p) => p.n === CHOSEN[(customer - 1) % CHOSEN.length]).points);

/** Draws one pattern on a canvas, bit by bit. Nothing is drawn twice, so it stays fast on a small computer. */
export class Drawing {
  constructor(canvas, margin = 0.75) {
    Object.assign(this, { canvas, margin, pen: canvas.getContext("2d"), strokes: [], path: null });
  }

  /** `unit` is half the distance between two keys, in CSS pixels. */
  resize(unit) {
    const scale = Math.min(2, devicePixelRatio || 1);
    this.unit = unit * scale;
    this.canvas.width = Math.round((2 * COLS + 2 * this.margin) * this.unit);
    this.canvas.height = Math.round((2 * ROWS + 2 * this.margin) * this.unit);
    this.canvas.style.width = `${this.canvas.width / scale}px`;
    this.canvas.style.height = `${this.canvas.height / scale}px`;
    const strokes = this.strokes;
    this.strokes = [];
    for (const stroke of strokes) this.powder(...stroke);
  }

  use(path) { this.path = path; this.clear(); }
  clear() { this.pen.clearRect(0, 0, this.canvas.width, this.canvas.height); this.strokes = []; }

  /** The spot at `part` of the line, from 0 to 1, in canvas pixels. */
  at(part) {
    const n = this.path.length, i = Math.min(part, 1) * n, a = this.path[Math.floor(i) % n], b = this.path[(Math.floor(i) + 1) % n], t = i % 1;
    return [(this.margin + a.x + (b.x - a.x) * t) * this.unit, (this.margin + a.y + (b.y - a.y) * t) * this.unit];
  }

  /** Rice flour falling from the fingers: many small soft grains instead of one clean line. */
  powder(from, to, color, thickness = 1) {
    if (to <= from) return;
    this.strokes.push([from, to, color, thickness]);
    const { pen, unit } = this, radius = unit * 0.052 * thickness, step = 0.00026 * Math.max(1, 60 / unit);
    pen.fillStyle = color;
    for (let part = from; part < to; part += step) {
      const [x, y] = this.at(part);
      pen.globalAlpha = 0.5 + Math.random() * 0.4;
      pen.beginPath();
      pen.arc(x + (Math.random() - 0.5) * radius * 0.5, y + (Math.random() - 0.5) * radius * 0.5, radius * (0.8 + Math.random() * 0.35), 0, 7);
      pen.fill();
      if (Math.random() < 0.5) {  // a grain that fell beside the line
        const far = radius * (1.1 + Math.random() ** 3 * 3.2), turn = Math.random() * 7, size = Math.max(1, unit * 0.014);
        pen.globalAlpha = 0.25 + Math.random() * 0.5;
        pen.fillRect(x + Math.cos(turn) * far, y + Math.sin(turn) * far, size, size);
      }
    }
    pen.globalAlpha = 1;
  }

  /** A clean thin line, for the small patterns on the schedule. */
  line(from, to, color, width) {
    const { pen } = this;
    pen.beginPath();
    for (let i = 0, n = Math.ceil((to - from) * this.path.length); i <= n; i++) pen.lineTo(...this.at(from + ((to - from) * i) / n));
    Object.assign(pen, { strokeStyle: color, lineWidth: width * this.unit, lineCap: "round", lineJoin: "round" });
    pen.stroke();
  }

  dots(color, size) {
    this.pen.fillStyle = color;
    for (let key = 0; key < COLS * ROWS; key++) {
      this.pen.beginPath();
      this.pen.arc((this.margin + 1 + 2 * (key % COLS)) * this.unit, (this.margin + 1 + 2 * Math.floor(key / COLS)) * this.unit, size * this.unit, 0, 7);
      this.pen.fill();
    }
  }
}
