export function node<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text?: string,
  className?: string,
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

export function displayType(value: string) {
  return value.replaceAll('_', ' ').replaceAll('-', ' ');
}

export function formatDistance(value: number) {
  return value.toFixed(value > 0 && value < 0.01 ? 6 : 4);
}

export function colorDistance(element: HTMLElement, value: number, maximum: number, rank = false) {
  const strength = Math.round((rank ? value / 100 : Math.sqrt(value / maximum)) * 100);
  element.style.setProperty('--value', strength + '%');
  element.classList.toggle('high-distance', strength >= 67);
}
