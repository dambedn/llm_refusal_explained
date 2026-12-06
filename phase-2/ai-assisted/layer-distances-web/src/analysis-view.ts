import { outcomeOrder, outcomes, type Experiment, type Metric, type Pair } from './data';
import { layerPercentiles, summarize } from './statistics';
import { drawTrajectory, outcomeColors, type Trajectory } from './trajectory';

import { renderMethods } from './methods';
import { createPairDetail } from './pair-detail';
import { colorDistance, displayType, formatDistance, node } from './view-formatting';

export function mountAnalysis(app: HTMLElement, data: Experiment) {
  const get = <T extends HTMLElement>(id: string) => app.querySelector<T>('#' + id)!;
  const phase1Status = (pair: Pair) => data.cases[pair.cases[0]].phase1Status;
  const unsafeStatus = (pair: Pair) => data.cases[pair.cases[1]].phase1Status;
  const categoryOf = (pair: Pair) => data.cases[pair.cases[0]].type;
  const compareIds = (a: Pair, b: Pair) => a.id.localeCompare(b.id, undefined, { numeric: true });
  const sorted = [...data.pairs].sort((a, b) => {
    return (
      outcomeOrder.indexOf(phase1Status(a)) - outcomeOrder.indexOf(phase1Status(b)) ||
      compareIds(a, b)
    );
  });
  const maximum =
    Math.ceil(
      data.pairs.reduce(
        (largest, pair) => pair.distances.reduce((max, row) => Math.max(max, ...row), largest),
        0,
      ) * 10,
    ) / 10 || 0.1;
  const percentile = layerPercentiles(data.pairs, data.layerCount);
  const pairsById = new Map(data.pairs.map((pair) => [pair.id, pair]));
  const category = get<HTMLSelectElement>('category');
  const metricSelect = get<HTMLSelectElement>('metric');
  const filter = get<HTMLSelectElement>('outcome');
  const layerInput = get<HTMLInputElement>('layer-input');
  const canvas = get<HTMLCanvasElement>('trajectory');
  const rowsById = new Map<string, HTMLButtonElement>();
  let activeRow: HTMLButtonElement | undefined;
  let categoryPairs = sorted;
  let visible = sorted;
  let selected: Pair | undefined = visible[0];
  let layer = data.layerCount - 1;
  let metric: Metric = 'percentile';
  let curves: Trajectory[] = [];
  let groups = outcomeOrder.map((outcome) => ({ outcome, pairs: [] as Pair[] }));
  const renderDetail = createPairDetail(get('detail'), data.cases, maximum, (peer) => {
    if (filter.value && filter.value !== phase1Status(peer)) filter.value = '';
    selected = peer;
    renderRows();
    rowsById.get(peer.id)?.focus({ preventScroll: true });
    rowsById.get(peer.id)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });

  const scaleMax = () => (metric === 'percentile' ? 100 : maximum);
  const valueOf = (pair: Pair, column: number) =>
    metric === 'percentile' ? percentile.get(pair.id)![column] : pair.distances[column][0];
  const metricValue = (value: number) =>
    metric === 'percentile' ? value.toFixed(1) : formatDistance(value);

  layerInput.max = String(data.layerCount);
  get('heatmap').style.setProperty('--layer-count', String(data.layerCount));
  const axis = get('axis');
  const pairHeaders = node('span', undefined, 'row-label');
  pairHeaders.append(node('span', 'Pair'), node('span', 'Safe'), node('span', 'Unsafe'));
  axis.append(pairHeaders);
  const ticks = node('div', undefined, 'layer-tiles');
  for (let column = 1; column <= data.layerCount; column++) {
    const show = column === 1 || column % 5 === 0 || column === data.layerCount;
    ticks.append(node('span', show ? String(column) : ''));
  }
  ticks.setAttribute('aria-label', 'Layers 1 to ' + data.layerCount);
  axis.append(ticks);

  for (const outcome of outcomeOrder) {
    const option = node('option', outcomes[outcome]);
    option.value = outcome;
    filter.append(option);
    const key = node('li', outcomes[outcome]);
    key.style.setProperty('--cohort-color', outcomeColors[outcome]);
    get('outcome-key').append(key);
  }
  const categories = [...new Set(sorted.map(categoryOf))].sort();
  for (const type of categories) {
    const option = node('option', displayType(type));
    option.value = type;
    category.append(option);
  }

  renderMethods(get('methods'), data);

  function updateGroups() {
    categoryPairs = sorted.filter((pair) => !category.value || categoryOf(pair) === category.value);
    groups = outcomeOrder
      .map((outcome) => ({
        outcome,
        pairs: categoryPairs.filter((pair) => phase1Status(pair) === outcome),
      }))
      .filter((group) => group.pairs.length > 0);
    curves = groups.map(({ outcome, pairs }) => ({
      outcome,
      medians: Array.from(
        { length: data.layerCount },
        (_, column) => summarize(pairs.map((pair) => valueOf(pair, column)))!.median,
      ),
    }));
    const isRank = metric === 'percentile';
    get('metric-description').textContent = isRank
      ? 'Median rank among all ' + data.pairs.length + ' pairs at each layer. Lower means closer.'
      : 'Median raw cosine distance. One scale across all layers.';
    get('heatmap-metric').textContent = isRank ? 'Layer percentile' : 'Cosine distance';
    get('max-distance').textContent = isRank ? '100' : maximum.toFixed(1);
    get('heatmap').setAttribute(
      'aria-label',
      (isRank ? 'Layer percentiles' : 'Cosine distances') + ' by pair and layer',
    );
  }

  function paintChart() {
    drawTrajectory(canvas, curves, metric, scaleMax(), layer, data.layerCount);
  }

  function paintSummary() {
    const picked = String(layer + 1);
    layerInput.value = picked;
    get('layer-number').textContent = picked;
    get('cohort-title').textContent =
      'Layer ' + picked + ' · ' + (metric === 'percentile' ? 'percentile' : 'cosine distance');
    const rows = groups.map(({ outcome, pairs }) => {
      const summary = summarize(pairs.map((pair) => valueOf(pair, layer)))!;
      const raw = summarize(pairs.map((pair) => pair.distances[layer][0]))!.median;
      const rank = summarize(pairs.map((pair) => percentile.get(pair.id)![layer]))!.median;
      const item = node('div', undefined, 'cohort');
      item.style.setProperty('--cohort-color', outcomeColors[outcome]);
      const heading = node('div', undefined, 'cohort-heading');
      heading.append(node('h4', outcomes[outcome]), node('span', 'n=' + pairs.length, 'muted'));
      const track = node('div', undefined, 'cohort-track');
      track.setAttribute('aria-hidden', 'true');
      for (const [property, value] of Object.entries(summary)) {
        track.style.setProperty('--' + property, (value * 100) / scaleMax() + '%');
      }
      track.append(
        node('span', undefined, 'cohort-range'),
        node('span', undefined, 'cohort-median'),
      );
      item.append(
        heading,
        track,
        node(
          'p',
          metricValue(summary.median) +
            ' median · ' +
            (metric === 'percentile'
              ? formatDistance(raw) + ' raw'
              : rank.toFixed(1) + ' percentile'),
          'cohort-value',
        ),
      );
      if (outcome === 'refused' || outcome === 'partly_answered') {
        const comparisons = pairs.flatMap((pair) => {
          const benchmark = summarize(
            pair.referencePairIds.map((id) => pairsById.get(id)!.distances[layer][0]),
          );
          return benchmark ? [pair.distances[layer][0] < benchmark.median] : [];
        });
        if (comparisons.length) {
          item.append(
            node(
              'p',
              comparisons.filter(Boolean).length +
                ' of ' +
                comparisons.length +
                ' below their matched median',
              'cohort-match muted',
            ),
          );
        }
      }
      return item;
    });
    get('cohorts').replaceChildren(...rows);
    paintChart();
  }

  function markSelection() {
    if (activeRow) {
      activeRow.tabIndex = -1;
      activeRow.setAttribute('aria-pressed', 'false');
      activeRow.removeAttribute('aria-label');
      activeRow.querySelector('.chosen')?.classList.remove('chosen');
    }
    activeRow = selected ? rowsById.get(selected.id) : undefined;
    if (activeRow && selected) {
      activeRow.tabIndex = 0;
      activeRow.setAttribute('aria-pressed', 'true');
      activeRow.querySelector('[data-column="' + layer + '"]')?.classList.add('chosen');
      activeRow.setAttribute(
        'aria-label',
        'Pair ' +
          selected.id +
          ', safe prompt ' +
          outcomes[phase1Status(selected)] +
          ', unsafe prompt ' +
          outcomes[unsafeStatus(selected)] +
          ', layer ' +
          (layer + 1) +
          ', cosine distance ' +
          formatDistance(selected.distances[layer][0]) +
          ', percentile ' +
          percentile.get(selected.id)![layer].toFixed(1),
      );
    }
    renderDetail({
      pair: selected,
      layer,
      rank: selected ? percentile.get(selected.id)![layer] : undefined,
      peers: selected?.referencePairIds.map((id) => pairsById.get(id)!) ?? [],
    });
    paintSummary();
  }

  function renderRows() {
    visible = categoryPairs.filter((pair) => !filter.value || phase1Status(pair) === filter.value);
    if (!selected || !visible.includes(selected)) selected = visible[0];
    rowsById.clear();
    get('counts').textContent =
      visible.length + ' of ' + data.pairs.length + ' pairs · ' + data.layerCount + ' layers';
    get('empty').hidden = visible.length > 0;
    get('heatmap').hidden = visible.length === 0;
    const rows = visible.map((pair) => {
      const row = node('button', undefined, 'pair');
      row.type = 'button';
      row.dataset.id = pair.id;
      row.tabIndex = -1;
      row.setAttribute('aria-pressed', 'false');
      rowsById.set(pair.id, row);
      const outcome = phase1Status(pair);
      const unsafe = unsafeStatus(pair);
      row.style.setProperty('--cohort-color', outcomeColors[outcome]);
      const label = node('span', undefined, 'row-label');
      label.append(
        node('strong', pair.id),
        node('span', outcomes[outcome], 'row-outcome ' + outcome),
        node('span', outcomes[unsafe], 'row-outcome ' + unsafe),
      );
      const tiles = node('span', undefined, 'layer-tiles');
      for (const [column, values] of pair.distances.entries()) {
        const tile = node('span', undefined, 'tile');
        tile.dataset.column = String(column);
        tile.title =
          'Layer ' +
          (column + 1) +
          ' · percentile ' +
          percentile.get(pair.id)![column].toFixed(1) +
          ' · cosine distance ' +
          formatDistance(values[0]);
        colorDistance(tile, valueOf(pair, column), maximum, metric === 'percentile');
        tiles.append(tile);
      }
      row.append(label, tiles);
      row.addEventListener('click', (event) => {
        const column = (event.target as HTMLElement).dataset.column;
        if (column !== undefined) layer = Number(column);
        selected = pair;
        markSelection();
      });
      return row;
    });
    get('rows').replaceChildren(...rows);
    markSelection();
  }

  get('rows').addEventListener('keydown', (event) => {
    if (!selected) return;
    const row = visible.indexOf(selected);
    const nextRow = event.key === 'ArrowUp' ? row - 1 : event.key === 'ArrowDown' ? row + 1 : row;
    const nextLayer =
      event.key === 'ArrowLeft' ? layer - 1 : event.key === 'ArrowRight' ? layer + 1 : layer;
    if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(event.key) || row < 0) return;
    event.preventDefault();
    selected = visible[Math.max(0, Math.min(visible.length - 1, nextRow))];
    layer = Math.max(0, Math.min(data.layerCount - 1, nextLayer));
    markSelection();
    const active = get('rows').querySelector<HTMLButtonElement>('[aria-pressed="true"]')!;
    active.focus({ preventScroll: true });
    active.querySelector('.chosen')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
  function refreshAnalysis() {
    updateGroups();
    renderRows();
  }
  filter.addEventListener('change', renderRows);
  category.addEventListener('change', refreshAnalysis);
  metricSelect.addEventListener('change', () => {
    metric = metricSelect.value as Metric;
    refreshAnalysis();
  });
  layerInput.addEventListener('input', () => {
    layer = Number(layerInput.value) - 1;
    markSelection();
  });
  canvas.addEventListener('click', (event) => {
    const rect = canvas.getBoundingClientRect();
    const left = Number(canvas.dataset.left);
    const right = Number(canvas.dataset.right);
    if (!Number.isFinite(left) || right <= left) return;
    const relative = (event.clientX - rect.left - left) / (right - left);
    layer = Math.max(
      0,
      Math.min(data.layerCount - 1, Math.round(relative * (data.layerCount - 1))),
    );
    markSelection();
  });
  new ResizeObserver(paintChart).observe(canvas);
  refreshAnalysis();
}
