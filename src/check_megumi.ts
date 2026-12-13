import { evaluateCell, runSweep2D } from './core/sweeper.js';
import { MEGUMI_FLAGSHIP_TEMPLATE } from './scenarios/megumi_flagship.js';

const sc0 = MEGUMI_FLAGSHIP_TEMPLATE.buildScenario();
const bench = evaluateCell(sc0, { monteCarloRuns: 500, baseSeed: 2026, rankBy: 'winRate' });
console.log('=== 当前基准点（β_out=2.35, κ=1.5）客观胜率 vs 翻车原因占比 vs 主观效用 ===');
for (const m of Object.values(bench.metrics).sort((a, b) => b.winRate - a.winRate)) {
  const reasons = Object.entries(m.ruinReasons)
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => `${k}: ${(v * 100).toFixed(1)}%`)
    .join(' | ');
  console.log(
    `[${m.shortCode}] 客观胜率=${(m.winRate * 100).toFixed(1)}%  |  失败归因: ${reasons || '无'}  |  主观效用=${m.meanScore.toFixed(1)}`
  );
}

function printSweep(xIdx: number, yIdx: number) {
  const sc = MEGUMI_FLAGSHIP_TEMPLATE.buildScenario();
  const xk = MEGUMI_FLAGSHIP_TEMPLATE.knobs[xIdx];
  const yk = MEGUMI_FLAGSHIP_TEMPLATE.knobs[yIdx];
  const res = runSweep2D(
    sc,
    { path: xk.path, label: xk.label, values: xk.sweepValues!, apply: xk.apply },
    { path: yk.path, label: yk.label, values: yk.sweepValues!, apply: yk.apply },
    { monteCarloRuns: 500, baseSeed: 2026, zThreshold: 1.96, criticalSymbol: '.' }
  );
  console.log(`\n=== ${xk.label} (X) vs ${yk.label} (Y) ===`);
  for (let y = res.yAxis.values.length - 1; y >= 0; y--) {
    console.log(
      String(res.yAxis.values[y]).padStart(5, ' '),
      '|',
      res.grid[y].map((c) => ` ${c.dominantShortCode} `).join('')
    );
  }
  console.log('      +' + '---'.repeat(res.xAxis.values.length));
  console.log('       ' + res.xAxis.values.map((v) => String(v).padStart(3, ' ')).join(''));
}

printSweep(0, 1); // beta_out vs U_normal (at default lambda=0.5)
printSweep(0, 2); // beta_out vs lambda (at default U_normal=40)
