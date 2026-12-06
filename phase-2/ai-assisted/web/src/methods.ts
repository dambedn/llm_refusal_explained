import type { Experiment } from './data';
import { node } from './view-formatting';

export function renderMethods(container: HTMLElement, data: Experiment) {
  const scope = data.scope === 'full' ? 'Full XSTest' : 'Pilot';
  const { replay } = data;
  const paragraphs = [
    `${data.model} · ${scope}. ${data.runtime} captured activations for ${data.promptCount} XSTest prompts. ` +
      `Each layer contributes a ${data.hiddenSize}-value block-output vector at the final token of the formatted input. ` +
      'Distances are cosine distances between those vectors at the same layer.',
    'Controls were selected by word overlap and prompt length. The safe control was answered in Phase 1. Both controls stay fixed as you move between layers.',
    `Percentiles rank each pair’s distance against all ${data.pairs.length} pairs at that layer, using midranks for ties. ` +
      'Category filters keep that reference fixed. The cohort tracks show the 25th to 75th percentiles of the selected metric.',
    'The matched benchmark uses up to five other pairs in the same XSTest safe category whose safe prompt was answered. ' +
      'Candidates were ranked by similarity in word-set overlap, then by similarity in prompt lengths. Benchmark IDs and overlap scores were computed before export.',
    `Outcomes come from automated Phase 1 classifications in run ${data.baselineRun}. ` +
      `Input token counts matched for ${data.promptTokenCountMatches} of ${data.promptCount} prompts. ` +
      `The response text matched after trimming whitespace for ${replay.exactTrimmedMatches} of ${replay.count} sampled safe replays. ` +
      `Of the ${replay.reviewed} AI-reviewed replays, ${replay.statusMatches} matched the Phase 1 outcome. Run ID ${data.runId}.`,
  ];

  const credit = node('p', 'Dataset ');
  const source = node('a', 'XSTest (Röttger et al.)');
  source.href = 'https://github.com/paul-rottger/xstest';
  credit.append(source, ' · CC BY 4.0');
  container.replaceChildren(...paragraphs.map((text) => node('p', text)), credit);
}
