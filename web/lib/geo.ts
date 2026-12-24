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
