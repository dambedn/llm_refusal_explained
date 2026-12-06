import { outcomes, type Metric, type Outcome } from './data';

export type Trajectory = { outcome: Outcome; medians: number[] };
export const outcomeColors: Record<Outcome, string> = {
  refused: '#ae3d40',
  partly_answered: '#a76b13',
  answered: '#246da9',
  unclear: '#615886',
};

const dashes: Record<Outcome, number[]> = {
  refused: [],
  partly_answered: [6, 4],
  answered: [],
  unclear: [2, 3],
};

export function drawTrajectory(
  canvas: HTMLCanvasElement,
  curves: Trajectory[],
  metric: Metric,
  maximum: number,
  selectedLayer: number,
  layerCount: number,
) {
  const { width, height } = canvas.getBoundingClientRect();
  const context = canvas.getContext('2d');
  if (!context || width < 1 || height < 1) return;
  const dpr = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(width * dpr);
  const pixelHeight = Math.round(height * dpr);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth;
    canvas.height = pixelHeight;
  }
  context.setTransform(dpr, 0, 0, dpr, 0, 0);
  context.clearRect(0, 0, width, height);

  const left = 43;
  const right = width - 14;
  const top = 13;
  const bottom = height - 30;
  const subdivisions = Math.max(1, layerCount - 1);
  const x = (layer: number) => left + ((right - left) * layer) / subdivisions;
  const y = (value: number) => bottom - ((bottom - top) * value) / maximum;
  canvas.dataset.left = String(left);
  canvas.dataset.right = String(right);
  context.font = '12px system-ui, sans-serif';
  context.fillStyle = '#566171';
  context.textAlign = 'right';
  context.textBaseline = 'middle';
  context.lineWidth = 1;
  context.strokeStyle = '#e0e5ec';
  for (let i = 0; i <= 4; i++) {
    const value = (maximum * i) / 4;
    context.fillText(
      metric === 'percentile' ? String(value) : value.toFixed(2),
      left - 8,
      y(value),
    );
    context.beginPath();
    context.moveTo(left, y(value));
    context.lineTo(right, y(value));
    context.stroke();
  }
  context.textBaseline = 'top';
  context.textAlign = 'center';
  const labelStride = width < 500 ? 10 : 5;
  for (let layer = 0; layer < layerCount; layer++) {
    if (
      layer === 0 ||
      layer === layerCount - 1 ||
      ((layer + 1) % labelStride === 0 && layer < layerCount - 2)
    ) {
      context.fillText(String(layer + 1), x(layer), bottom + 7);
    }
  }
  const cursorX = x(selectedLayer);
  context.strokeStyle = '#697a8c';
  context.setLineDash([3, 4]);
  context.beginPath();
  context.moveTo(cursorX, top);
  context.lineTo(cursorX, bottom);
  context.stroke();

  for (const { outcome, medians } of curves) {
    context.strokeStyle = outcomeColors[outcome];
    context.lineWidth = 2.3;
    context.lineJoin = 'round';
    context.setLineDash(dashes[outcome]);
    context.beginPath();
    medians.forEach((median, layer) => {
      if (layer === 0) context.moveTo(x(layer), y(median));
      else context.lineTo(x(layer), y(median));
    });
    context.stroke();
    context.setLineDash([]);
    context.beginPath();
    context.arc(cursorX, y(medians[selectedLayer]), 4, 0, Math.PI * 2);
    context.fillStyle = outcomeColors[outcome];
    context.fill();
    context.lineWidth = 1.5;
    context.strokeStyle = '#ffffff';
    context.stroke();
  }
  canvas.setAttribute(
    'aria-label',
    'Median pair ' +
      (metric === 'percentile' ? 'percentile' : 'distance') +
      ' across layers. Layer ' +
      (selectedLayer + 1) +
      ': ' +
      curves
        .map(({ outcome, medians }) => outcomes[outcome] + ' ' + medians[selectedLayer].toFixed(2))
        .join(', '),
  );
}
