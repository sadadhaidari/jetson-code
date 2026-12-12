type Sample = [number, number | null];

// Group by time because the demo history and live readings have different sample rates.
export function trendPoints(samples: Sample[], width: number): Sample[] {
  if (samples.length < 3) return samples;
  const span = samples.at(-1)![0] - samples[0][0];
  const seconds = Math.max(1, Math.ceil(span * 5 / Math.max(width, 1)));
  const points: Sample[] = [];
  let start = 0;
  let sum = 0;
  let count = 0;
  for (const [second, value] of samples) {
    if (count && (value === null || second - start >= seconds)) {
      points.push([start, sum / count]);
      sum = count = 0;
    }
    if (value === null) {
      points.push([second, null]);
    } else {
      if (!count) start = second;
      sum += value;
      count++;
    }
  }
  if (count) points.push([start, sum / count]);
  return points;
}
