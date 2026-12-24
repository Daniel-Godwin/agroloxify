// Small geometry helpers for marking a plot. The backend checks and measures
// the saved boundary itself; these only guide the owner while drawing.

export type Corner = [lng: number, lat: number];

const EARTH_RADIUS_M = 6_371_008.8;
const rad = (degrees: number) => (degrees * Math.PI) / 180;

/** Area in hectares of the shape these corners make, in the order given. */
export function areaHectares(corners: Corner[]): number {
  let sum = 0;
  corners.forEach(([lng1, lat1], i) => {
    const [lng2, lat2] = corners[(i + 1) % corners.length];
    sum += rad(lng2 - lng1) * (2 + Math.sin(rad(lat1)) + Math.sin(rad(lat2)));
  });
  return Math.abs((sum * EARTH_RADIUS_M ** 2) / 2) / 10_000;
}

/** True if any two sides that do not share a corner cross each other. */
export function sidesCross(corners: Corner[]): boolean {
  const turn = (a: Corner, b: Corner, c: Corner) =>
    Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
  const n = corners.length;
  for (let i = 0; i < n; i++) {
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue; // these two sides share corner 0
      const [a, b] = [corners[i], corners[i + 1]];
      const [c, d] = [corners[j], corners[(j + 1) % n]];
      if (turn(a, b, c) !== turn(a, b, d) && turn(c, d, a) !== turn(c, d, b)) {
        return true;
      }
    }
  }
  return false;
}

/**
 * Reads "latitude, longitude" as Google Maps shows it, or a full Google Maps
 * link. Shortened links hold no coordinates, so they give null.
 */
export function parseCoordinates(text: string): Corner | null {
  const number = "(-?\\d{1,3}(?:\\.\\d+)?)";
  const match = /^\s*https?:/i.test(text)
    ? // A dropped pin (!3d…!4d…) is more exact than the map centre (@…).
      (text.match(new RegExp(`!3d${number}!4d${number}`)) ??
      text.match(new RegExp(`[@=/]${number},(?:\\+|%20)?${number}`)))
    : text.match(new RegExp(`^\\s*\\(?${number}\\s*[,\\s]\\s*${number}\\)?\\s*$`));
  if (!match) return null;
  const [lat, lng] = [Number(match[1]), Number(match[2])];
  return Math.abs(lat) <= 85 && Math.abs(lng) <= 180 ? [lng, lat] : null;
}

/**
 * Divides an outline along the straight line through two points. Null if that
 * line misses the plot, or cuts it into more than two pieces.
 */
export function splitOutline(
  corners: Corner[],
  [a, b]: [Corner, Corner],
): [Corner[], Corner[]] | null {
  // Positive on one side of the line, negative on the other.
  const side = (c: Corner) =>
    (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  const left: Corner[] = [];
  const right: Corner[] = [];
  let crossings = 0;
  corners.forEach((corner, i) => {
    const next = corners[(i + 1) % corners.length];
    const [here, there] = [side(corner), side(next)];
    (here >= 0 ? left : right).push(corner);
    if (here >= 0 !== there >= 0) {
      const t = here / (here - there);
      const cut: Corner = [
        corner[0] + t * (next[0] - corner[0]),
        corner[1] + t * (next[1] - corner[1]),
      ];
      left.push(cut);
      right.push(cut);
      crossings += 1;
    }
  });
  return crossings === 2 ? [left, right] : null;
}

function middle(corners: Corner[]): Corner {
  const mean = (axis: 0 | 1) =>
    corners.reduce((sum, c) => sum + c[axis], 0) / corners.length;
  return [mean(0), mean(1)];
}

/** Which way one section lies from the other, like "north-west". */
export function compassDirection(from: Corner[], to: Corner[]): string {
  const [a, b] = [middle(from), middle(to)];
  const east = (b[0] - a[0]) * Math.cos(rad(a[1]));
  const eighth = Math.round(Math.atan2(b[1] - a[1], east) / (Math.PI / 4));
  return [
    "east",
    "north-east",
    "north",
    "north-west",
    "west",
    "south-west",
    "south",
    "south-east",
  ][(eighth + 8) % 8];
}

/** An east to west line across the middle of a plot, reaching just past it. */
export function middleLine(corners: Corner[]): [Corner, Corner] {
  const lngs = corners.map((c) => c[0]);
  const lats = corners.map((c) => c[1]);
  const [west, east] = [Math.min(...lngs), Math.max(...lngs)];
  const lat = (Math.min(...lats) + Math.max(...lats)) / 2;
  const past = (east - west) * 0.1;
  return [
    [west - past, lat],
    [east + past, lat],
  ];
}
