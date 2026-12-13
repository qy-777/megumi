/**
 * Runs all 8 V2 Core Orthogonal Cases (V2-1 to V2-8) + Zero-Overhead Background Equivalence Check,
 * saves raw Monte Carlo results to `v2_audit_raw_results.json`, and prints 2D ASCII phase maps.
 */

import { writeFileSync } from 'node:fs';
import { evaluateCell, runSweep2D } from './core/sweeper.js';
import { V2_5_TEMPLATE, V2_TEMPLATES } from './scenarios/v2_orthogonal_suite.js';

const results: Record<string, unknown> = {};
const tStart = performance.now();

// V2-5 Equivalence Check: N=5 (with 3 zero-budget background agents) vs N=2 (without background agents)
const sWithBg = V2_5_TEMPLATE.buildScenario();
const sNoBg = V2_5_TEMPLATE.buildScenario();
sNoBg.agents = sNoBg.agents.slice(0, 2);
const rWithBg = evaluateCell(sWithBg, { monteCarloRuns: 250, baseSeed: 8888 });
const rNoBg = evaluateCell(sNoBg, { monteCarloRuns: 250, baseSeed: 8888 });
const bgMaxDiff = Math.max(
  ...Object.keys(rWithBg.metrics).map((k) =>
    Math.abs(rWithBg.metrics[k].meanScore - rNoBg.metrics[k].meanScore)
  )
);
results['V2_5_background_equivalence'] = {
  withBg: rWithBg.metrics,
  noBg: rNoBg.metrics,
  maxAbsDiff: bgMaxDiff,
};
console.log(`[V2-5 BG Check] With 3 zero-budget background agents vs without: max |meanScore diff| = ${bgMaxDiff}`);

function knobKey(path: string | string[]): string {
  return Array.isArray(path) ? path.join('|') : path;
}

for (const tmpl of V2_TEMPLATES) {
  const xKnob = tmpl.knobs.find((k) => knobKey(k.path) === tmpl.defaultAxes.xPath)!;
  const yKnob = tmpl.knobs.find((k) => knobKey(k.path) === tmpl.defaultAxes.yPath)!;
  const scenario = tmpl.buildScenario();

  const sweep = runSweep2D(
    scenario,
    { path: xKnob.path, label: xKnob.label, values: xKnob.sweepValues!, apply: xKnob.apply },
    { path: yKnob.path, label: yKnob.label, values: yKnob.sweepValues!, apply: yKnob.apply },
    { monteCarloRuns: 500, baseSeed: 2026, zThreshold: 1.96, criticalSymbol: '.' }
  );

  const asciiLines: string[] = [];
  for (let yIdx = sweep.yAxis.values.length - 1; yIdx >= 0; yIdx--) {
    const yLbl = String(sweep.yAxis.values[yIdx]).padStart(5, ' ');
    const row = sweep.grid[yIdx].map((c) => ` ${c.dominantShortCode} `).join('');
    asciiLines.push(`${yLbl} |${row}`);
  }
  asciiLines.push('      +' + '---'.repeat(sweep.xAxis.values.length));
  asciiLines.push('       ' + sweep.xAxis.values.map((v) => String(v).padStart(3, ' ')).join(''));

  const totalCells = sweep.xAxis.values.length * sweep.yAxis.values.length;
  const criticalCells = sweep.grid.flat().filter((c) => c.isCriticalBand).length;

  console.log(`\n=== ${tmpl.id} (${sweep.elapsedMs.toFixed(0)} ms, critical: ${criticalCells}/${totalCells}) ===`);
  console.log(asciiLines.join('\n'));

  results[tmpl.id] = {
    xAxis: sweep.xAxis,
    yAxis: sweep.yAxis,
    criticalCells,
    totalCells,
    elapsedMs: sweep.elapsedMs,
    asciiMap: asciiLines,
    grid: sweep.grid.map((row) =>
      row.map((cell) => ({
        x: cell.x,
        y: cell.y,
        dominant: cell.dominantShortCode,
        isCriticalBand: cell.isCriticalBand,
        metrics: cell.metrics,
      }))
    ),
  };
}

writeFileSync(
  '/Users/wu/.gemini/antigravity/scratch/noisy-screening-lab/v2_audit_raw_results.json',
  JSON.stringify(results, null, 2)
);
console.log(`\nSaved V2 raw audit data to v2_audit_raw_results.json (total ${(performance.now() - tStart).toFixed(0)} ms).`);
