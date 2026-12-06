import './layout.css';
import './analysis.css';
import { mountAnalysis } from './analysis-view';
import { loadExperiment } from './data';

async function start() {
  const analysis = document.querySelector<HTMLElement>('#analysis')!;
  const facts = document.querySelector<HTMLDListElement>('.page-facts')!;
  const status = document.querySelector<HTMLElement>('#load-status')!;

  try {
    const data = await loadExperiment();
    const counts = [
      ['Prompt pairs', data.pairs.length],
      ['Model layers', data.layerCount],
      ['Dataset prompts', data.promptCount],
    ] as const;

    mountAnalysis(analysis, data);
    for (const [label, value] of counts) {
      const item = document.createElement('div');
      const term = document.createElement('dt');
      const count = document.createElement('dd');
      term.textContent = label;
      count.textContent = String(value);
      item.append(term, count);
      facts.append(item);
    }
    analysis.hidden = false;
    status.hidden = true;
  } catch (error) {
    status.setAttribute('role', 'alert');
    status.textContent =
      error instanceof Error ? error.message : 'Could not open the layer distances analysis.';
  }
}

void start();
