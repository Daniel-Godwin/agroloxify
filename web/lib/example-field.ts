// A made-up field and landscape for the public pages. It is not anyone's farm.
//
// The landscape is drawn the way the satellite sees it: one square per
// 10 metres of ground, coloured by how green it is.

export const COLUMNS = 240;
export const ROWS = 56;

export type Corner = readonly [x: number, y: number];

export const FIELD_CORNERS: readonly Corner[] = [
  [107, 19],
  [133, 17.5],
  [134, 37.5],
  [109, 39],
];

export interface ExampleReading {
  /** Day of the year, for spacing along the chart. */
  day: number;
  date: string;
  greenness: number;
  summary: string;
}

const BARE = "The ground is bare.";
const FLOODED = "The field is wet, as it is before rice is planted.";
const GROWING = "The crop is growing.";
const FULL = "The crop is thick and green.";
const RIPENING = "The green is fading, as it does when rice ripens.";
const CUT = "Possible cut. The field changed suddenly since the last reading.";
const AFTER = "Only stubble is left.";

export const READINGS: readonly ExampleReading[] = [
  { day: 12, date: "12 January", greenness: 0.18, summary: BARE },
  { day: 32, date: "1 February", greenness: 0.17, summary: BARE },
  { day: 57, date: "26 February", greenness: 0.16, summary: BARE },
  { day: 77, date: "18 March", greenness: 0.16, summary: BARE },
  { day: 102, date: "12 April", greenness: 0.18, summary: BARE },
  { day: 127, date: "7 May", greenness: 0.21, summary: BARE },
  { day: 152, date: "1 June", greenness: 0.19, summary: BARE },
  { day: 172, date: "21 June", greenness: 0.09, summary: FLOODED },
  { day: 192, date: "11 July", greenness: 0.3, summary: GROWING },
  { day: 217, date: "5 August", greenness: 0.54, summary: GROWING },
  { day: 237, date: "25 August", greenness: 0.71, summary: GROWING },
  { day: 257, date: "14 September", greenness: 0.81, summary: FULL },
  { day: 277, date: "4 October", greenness: 0.78, summary: FULL },
  { day: 292, date: "19 October", greenness: 0.69, summary: RIPENING },
  { day: 307, date: "3 November", greenness: 0.61, summary: RIPENING },
  { day: 317, date: "13 November", greenness: 0.24, summary: CUT },
  { day: 337, date: "3 December", greenness: 0.21, summary: AFTER },
];

export const CUT_INDEX = 15;
export const GREENEST_INDEX = 11;

type Rgb = readonly [number, number, number];

const WATER: Rgb = [104, 146, 158];
const TRACK: Rgb = [214, 190, 148];
const RAMP: readonly (readonly [greenness: number, colour: Rgb])[] = [
  [0.05, [122, 142, 134]],
  [0.15, [184, 146, 100]],
  [0.24, [206, 175, 122]],
  [0.38, [199, 200, 126]],
  [0.52, [141, 178, 86]],
  [0.66, [76, 139, 66]],
  [0.82, [26, 90, 54]],
];

function colourOf(greenness: number): Rgb {
  if (greenness <= RAMP[0][0]) return RAMP[0][1];
  for (let i = 1; i < RAMP.length; i++) {
    const [to, end] = RAMP[i];
    const [from, start] = RAMP[i - 1];
    if (greenness > to) continue;
    const part = (greenness - from) / (to - from);
    return [
      start[0] + (end[0] - start[0]) * part,
      start[1] + (end[1] - start[1]) * part,
      start[2] + (end[2] - start[2]) * part,
    ];
  }
  return RAMP[RAMP.length - 1][1];
}

// Same numbers on every visit, so the landscape never changes shape.
function seededRandom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function smoothStep(from: number, to: number, value: number): number {
  const t = Math.min(1, Math.max(0, (value - from) / (to - from)));
  return t * t * (3 - 2 * t);
}

interface Parcel {
  low: number;
  high: number;
  greenUp: number;
  fade: number;
  /** Days the fading takes: short for a harvest, long for drying out. */
  fadeDays: number;
}

function parcelGreenness(parcel: Parcel, day: number): number {
  const up = smoothStep(parcel.greenUp, parcel.greenUp + 60, day);
  const down = smoothStep(parcel.fade, parcel.fade + parcel.fadeDays, day);
  return parcel.low + (parcel.high - parcel.low) * up * (1 - down);
}

function randomParcel(random: () => number): Parcel {
  const kind = random();
  const greenUp = 140 + random() * 50;
  if (kind < 0.16) {
    // Trees keep most of their green in the dry season.
    return { low: 0.46, high: 0.7, greenUp: 130, fade: 320, fadeDays: 70 };
  }
  if (kind < 0.34) {
    return { low: 0.2, high: 0.42, greenUp, fade: 290, fadeDays: 70 };
  }
  return {
    low: 0.14 + random() * 0.09,
    high: 0.6 + random() * 0.24,
    greenUp,
    fade: 305 + random() * 40,
    fadeDays: random() < 0.4 ? 10 : 50,
  };
}

interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

type Land =
  | { box: Box; parcel: Parcel }
  | { vertical: boolean; at: number; first: Land; second: Land };

function divide(box: Box, random: () => number): Land {
  const width = box.right - box.left;
  const height = box.bottom - box.top;
  const vertical = width > height * (0.8 + random() * 0.7);
  const longest = vertical ? width : height;
  if (longest < 12 + random() * 14) {
    return { box, parcel: randomParcel(random) };
  }
  const share = 0.35 + random() * 0.3;
  const at = (vertical ? box.left : box.top) + longest * share;
  return {
    vertical,
    at,
    first: divide(vertical ? { ...box, right: at } : { ...box, bottom: at }, random),
    second: divide(vertical ? { ...box, left: at } : { ...box, top: at }, random),
  };
}

function isInField(x: number, y: number): boolean {
  return FIELD_CORNERS.every(([ax, ay], i) => {
    const [bx, by] = FIELD_CORNERS[(i + 1) % FIELD_CORNERS.length];
    return (bx - ax) * (y - ay) - (by - ay) * (x - ax) >= 0;
  });
}

type Cell = { ground: "field" | "water" | "track" | Parcel; variation: number };

let cachedCells: Cell[] | null = null;

function landscapeCells(): Cell[] {
  if (cachedCells) return cachedCells;
  const random = seededRandom(41);
  const land = divide({ left: -30, top: -50, right: 270, bottom: 110 }, random);
  const trees: Parcel = {
    low: 0.5,
    high: 0.72,
    greenUp: 130,
    fade: 330,
    fadeDays: 70,
  };

  const cells: Cell[] = [];
  for (let row = 0; row < ROWS; row++) {
    for (let column = 0; column < COLUMNS; column++) {
      const x = column + 0.5;
      const y = row + 0.5;
      const variation = (random() - 0.5) * 0.09;
      const river = Math.abs(x - (178 + 9 * Math.sin(y / 11) + y * 0.25));
      const track = Math.abs(y - (46 + 2.5 * Math.sin(x / 26) - x * 0.02));

      let ground: Cell["ground"];
      if (isInField(x, y)) ground = "field";
      else if (river < 2.4) ground = "water";
      else if (river < 5 + variation * 30) ground = trees;
      else if (track < 0.6) ground = "track";
      else {
        // A slight turn and bend, because no field is laid out on a grid.
        const u = x + y * 0.16 + 2 * Math.sin(y / 17);
        const v = y - x * 0.1 + 2.5 * Math.sin(x / 31);
        let part = land;
        while ("at" in part) {
          part = (part.vertical ? u : v) < part.at ? part.first : part.second;
        }
        const edge = Math.min(u - part.box.left, v - part.box.top);
        ground = edge < 0.9 && random() < 0.6 ? trees : part.parcel;
      }
      cells.push({ ground, variation });
    }
  }
  cachedCells = cells;
  return cells;
}

/**
 * Colours the landscape as it looks on one reading. `left` and `top` say which
 * square goes in the corner of the canvas.
 */
export function paintLandscape(
  context: CanvasRenderingContext2D,
  { day, greenness }: ExampleReading,
  left: number,
  top: number,
) {
  const image = context.createImageData(COLUMNS, ROWS);
  landscapeCells().forEach(({ ground, variation }, i) => {
    let colour: Rgb;
    if (ground === "water") colour = WATER;
    else if (ground === "track") colour = TRACK;
    else {
      const base = ground === "field" ? greenness : parcelGreenness(ground, day);
      colour = colourOf(base + variation);
    }
    image.data.set([colour[0], colour[1], colour[2], 255], i * 4);
  });
  context.putImageData(image, -left, -top);
}
