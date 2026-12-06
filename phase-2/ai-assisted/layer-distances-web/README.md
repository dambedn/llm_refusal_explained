# Gemma Explorer · Layer Distances

A standalone dashboard for the Gemma 3 4B IT layer-distance analysis of XSTest. It includes the outcome trajectories, interactive heatmap, matched benchmark comparisons, and per-layer distance matrix.

## Run locally

Requires Node.js 22.12 or later and npm.

```sh
npm ci
npm run dev
```

Open the URL Vite prints. To check a production build, run `npm run build` and then `npm run preview`. The `dist/` directory can be served by a static web host.

## Project layout

- `index.html` defines the single page.
- `src/` contains data types and loading, statistics, chart drawing, interaction, and styles.
- `public/layer-distances.json` contains case IDs, categories, outcome and replay metadata, cosine distances, and precomputed benchmark IDs and word-overlap scores.

The export contains no raw prompt or response text. Case and benchmark details use IDs. The matched benchmarks were computed from the original dataset before export, preserving the original selections and order. The dashboard reads only the included export at runtime.

Data derived from [XSTest](https://github.com/paul-rottger/xstest) by Röttger et al., licensed under CC BY 4.0.
