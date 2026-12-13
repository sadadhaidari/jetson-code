export type Interval = { kind: string; start: number; end: number };
const eventKinds = ["slouch", "forward", "side", "pitch", "roll", "turn", "shoulders"];
export const isEvent = (row: Interval) => eventKinds.includes(row.kind);
export const lengthOf = (row: Interval) => row.end - row.start;

export function totals(log: { intervals: Interval[] }) {
  const events = log.intervals.filter(isEvent);
  let aligned = 0, tracked = 0, longest = 0;
  for (const row of log.intervals) {
    const seconds = lengthOf(row);
    if (!["missing", "setup", "paused"].includes(row.kind)) tracked += seconds;
    if (row.kind === "aligned") {
      aligned += seconds;
      longest = Math.max(longest, seconds);
    }
  }
  const seconds = events.reduce((sum, row) => sum + lengthOf(row), 0);
  const percent = tracked ? Math.round(100 * aligned / tracked) : null;
  return { events, seconds, tracked, aligned, longest, percent };
}
