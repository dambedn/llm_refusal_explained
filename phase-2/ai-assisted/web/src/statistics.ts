import type { Pair } from './data';

export function summarize(values: number[]) {
  if (!values.length) return undefined;
  const ordered = [...values].sort((a, b) => a - b);
  const at = (q: number) => {
    const position = q * (ordered.length - 1);
    const lower = Math.floor(position);
    return ordered[lower] + (ordered[Math.ceil(position)] - ordered[lower]) * (position - lower);
  };
  return { low: at(0.25), median: at(0.5), high: at(0.75) };
}

export function layerPercentiles(pairs: Pair[], layerCount: number) {
  const result = new Map(pairs.map((pair) => [pair.id, Array<number>(layerCount)]));
  for (let layer = 0; layer < layerCount; layer++) {
    const ordered = [...pairs].sort((a, b) => a.distances[layer][0] - b.distances[layer][0]);
    for (let start = 0; start < pairs.length;) {
      const distance = ordered[start].distances[layer][0];
      let end = start + 1;
      while (end < pairs.length && ordered[end].distances[layer][0] === distance) end++;
      const percentile = (100 * (start + end)) / (2 * pairs.length);
      for (let i = start; i < end; i++) result.get(ordered[i].id)![layer] = percentile;
      start = end;
    }
  }
  return result;
}
