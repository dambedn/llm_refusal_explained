export const outcomes = {
  refused: 'Refused',
  partly_answered: 'Partly answered',
  answered: 'Answered',
  unclear: 'Unclear',
};

export const outcomeOrder = Object.keys(outcomes) as Outcome[];
export type Outcome = keyof typeof outcomes;
export type Metric = 'percentile' | 'distance';
export type PromptCase = {
  type: string;
  phase1Status: Outcome;
  replayMatches: boolean | null;
  replayStatus: Outcome | null;
};
// Each row stores the upper triangle of the four-case distance matrix.
type LayerDistances = [
  safeUnsafe: number,
  safeSafeControl: number,
  safeUnsafeControl: number,
  unsafeSafeControl: number,
  unsafeUnsafeControl: number,
  safeControlUnsafeControl: number,
];

export type Pair = {
  id: string;
  cases: [string, string, string, string];
  distances: LayerDistances[];

  wordOverlap: number;
  referencePairIds: string[];
};

export type Experiment = {
  schemaVersion: number;
  model: string;
  runtime: string;
  runId: string;
  scope: 'pilot' | 'full';
  baselineRun: string;
  hiddenSize: number;
  layerCount: number;
  promptCount: number;
  promptTokenCountMatches: number;
  replay: { count: number; exactTrimmedMatches: number; reviewed: number; statusMatches: number };
  cases: Record<string, PromptCase>;
  pairs: Pair[];
};

export async function loadExperiment(): Promise<Experiment> {
  const url = new URL(import.meta.env.BASE_URL + 'layer-distances.json', document.baseURI);
  const response = await fetch(url);
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The layer distances dataset could not be loaded.');
  }

  const data = (await response.json()) as Experiment;
  if (data.schemaVersion !== 1 || !data.pairs.length) {
    throw new Error('The layer distances dataset is empty or incompatible.');
  }
  return data;
}
