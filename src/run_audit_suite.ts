/**
 * Runs all 7 Independent-Reviewer Orthogonal Cases (O1 - O7) + B1 Ideal Penetration check,
 * saves raw Monte Carlo results to `audit_raw_results.json`, and prints compact 2D ASCII maps.
 */

import { writeFileSync } from 'node:fs';
import { evaluateCell, runSweep2D, setByDotPath } from './core/sweeper.js';
import { ORTHOGONAL_TEMPLATES, O1_TEMPLATE } from './scenarios/orthogonal_suite.js';

const results: Record<string, unknown> = {};
const tStart = performance.now();

// B1: Ideal Penetration equivalence check (enabled:false vs beta:Infinity)
const sBypass = O1_TEMPLATE.buildScenario();
sBypass.environment.baseKernel.enabled = false;
const sInf = O1_TEMPLATE.buildScenario();
sInf.environment.baseKernel.enabled = true;
sInf.environment.baseKernel.beta = Infinity;

const b1Bypass = evaluateCell(sBypass, { monteCarloRuns: 300, baseSeed: 7777 });
const b1Inf = evaluateCell(sInf, { monteCarloRuns: 300, baseSeed: 7777 });
const b1MaxDiff = Math.max(
  ...Object.keys(b1Bypass.metrics).map((k) =>
    Math.abs(b1Bypass.metrics[k].meanScore - b1Inf.metrics[k].meanScore)
  )
);
results['B1_ideal_penetration_check'] = {
  bypassMetrics: b1Bypass.metrics,
  infMetrics: b1Inf.metrics,
  maxAbsMeanScoreDiff: b1MaxDiff,
};
console.log(`[B1] enabled:false vs beta:Infinity max |meanScore diff| = ${b1MaxDiff}`);

for (const tmpl of ORTHOGONAL_TEMPLATES) {
  const xKnob = tmpl.knobs.find((k) => k.path === tmpl.defaultAxes.xPath)!;
  const yKnob = tmpl.knobs.find((k) => k.path === tmpl.defaultAxes.yPath)!;
  const scenario = tmpl.buildScenario();

  const sweep = runSweep2D(
    scenario,
    { path: xKnob.path, label: xKnob.label, values: xKnob.sweepValues! },
    { path: yKnob.path, label: yKnob.label, values: yKnob.sweepValues! },
    { monteCarloRuns: 300, baseSeed: 2026, zThreshold: 1.96, criticalSymbol: '.' }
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
    criticalRatio: criticalCells / totalCells,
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
  '/Users/wu/.gemini/antigravity/scratch/noisy-screening-lab/audit_raw_results.json',
  JSON.stringify(results, null, 2)
);
console.log(`\nSaved raw audit data to audit_raw_results.json (total ${(performance.now() - tStart).toFixed(0)} ms).`);
