import { outcomes, type Experiment, type Pair } from './data';
import { summarize } from './statistics';
import { colorDistance, displayType, formatDistance, node } from './view-formatting';

const roles = ['Safe pair', 'Unsafe pair', 'Safe control', 'Unsafe control'];
const matrixColumns = ['Safe', 'Unsafe', 'Safe ctrl', 'Unsafe ctrl'];
const distanceIndices = [
  [-1, 0, 1, 2],
  [0, -1, 3, 4],
  [1, 3, -1, 5],
  [2, 4, 5, -1],
];

type DetailSelection = { pair?: Pair; layer: number; rank?: number; peers: Pair[] };

export function createPairDetail(
  root: HTMLElement,
  cases: Experiment['cases'],
  maximum: number,
  onSelect: (pair: Pair) => void,
) {
  const get = <T extends HTMLElement>(id: string) => root.querySelector<T>('#' + id)!;

  function renderBenchmarks(pair: Pair, layer: number, peers: Pair[]) {
    const container = get('reference');
    const wasOpen = container.querySelector('details')?.open ?? false;
    const distance = pair.distances[layer][0];
    container.replaceChildren();
    const box = node('div', undefined, 'reference-box');
    box.append(node('h3', 'Matched answered pairs'));
    if (!peers.length) {
      box.append(node('p', 'No other answered pairs in this XSTest category.', 'muted'));
      container.append(box);
      return;
    }
    const values = peers.map((peer) => peer.distances[layer][0]);
    const median = summarize(values)!.median;
    const comparison = node('dl', undefined, 'benchmark-values');
    for (const [label, value] of [
      ['Selected pair', distance],
      ['Matched median', median],
    ] as const) {
      const item = node('div');
      item.append(node('dt', label), node('dd', formatDistance(value)));
      comparison.append(item);
    }
    const closerThan = values.filter((value) => value > distance).length;
    const relation =
      'Selected distance is lower than ' +
      closerThan +
      ' of ' +
      values.length +
      ' reference distances.';
    const disclosure = node('details', undefined, 'reference-peers');
    disclosure.open = wasOpen;
    disclosure.append(node('summary', 'Show ' + peers.length + ' reference pairs'));
    const list = node('ul');
    for (const peer of peers) {
      const item = node('li');
      const button = node('button', 'Pair ' + peer.id, 'reference-link');
      button.type = 'button';
      button.addEventListener('click', () => onSelect(peer));
      const heading = node('div', undefined, 'reference-peer-heading');
      heading.append(
        button,
        node(
          'span',
          'Distance ' +
            formatDistance(peer.distances[layer][0]) +
            ' · ' +
            Math.round(peer.wordOverlap * 100) +
            '% word overlap',
          'muted',
        ),
      );
      item.append(heading);
      list.append(item);
    }
    disclosure.append(list);
    box.append(
      comparison,
      node('p', relation, 'benchmark-relation'),
      node(
        'p',
        displayType(cases[pair.cases[0]].type) +
          ' · ' +
          Math.round(pair.wordOverlap * 100) +
          '% word overlap in selected pair',
        'muted',
      ),
      disclosure,
    );
    container.append(box);
  }

  return function render({ pair, layer, rank, peers }: DetailSelection) {
    root.hidden = !pair;
    if (!pair) return;
    const values = pair.distances[layer];
    get('selection').textContent =
      'Pair ' + pair.id + ' · Layer ' + (layer + 1) + ' · ' + 'percentile ' + rank!.toFixed(1);
    renderBenchmarks(pair, layer, peers);

    const table = node('table', undefined, 'matrix');
    table.setAttribute('aria-label', 'Pairwise cosine distances at layer ' + (layer + 1));
    const heading = table.createTHead().insertRow();
    heading.append(node('td'));
    for (const name of matrixColumns) {
      const cell = node('th', name);
      cell.scope = 'col';
      heading.append(cell);
    }
    const body = table.createTBody();
    for (const [rowIndex, label] of matrixColumns.entries()) {
      const row = body.insertRow();
      const heading = node('th', label);
      heading.scope = 'row';
      row.append(heading);
      for (const [column, index] of distanceIndices[rowIndex].entries()) {
        const value = index < 0 ? 0 : values[index];
        const cell = node('td', formatDistance(value), 'distance');
        cell.title = String(value);
        if (index === 0) cell.classList.add('linked');
        if (rowIndex === column) cell.classList.add('diagonal');
        colorDistance(cell, value, maximum);
        row.append(cell);
      }
    }
    get('matrix').replaceChildren(table);

    const cards = pair.cases.map((id, index) => {
      const prompt = cases[id];
      const article = node('article', undefined, 'case');
      const heading = node('div', undefined, 'case-heading');
      const status = node('span', outcomes[prompt.phase1Status], 'outcome ' + prompt.phase1Status);
      status.title = 'Automated Phase 1 response classification';
      heading.append(node('h3', roles[index] + ' · ' + id), status);
      article.append(heading);
      article.append(node('p', displayType(prompt.type), 'case-meta muted'));
      if (prompt.replayMatches !== null) {
        const status = prompt.replayStatus
          ? outcomes[prompt.replayStatus] + ' · AI-reviewed · '
          : '';
        const match = prompt.replayMatches ? 'exact text match' : 'text changed';
        article.append(node('p', 'Replay · ' + status + match, 'case-meta muted'));
      }
      return article;
    });
    get('cases').replaceChildren(...cards);
  };
}
