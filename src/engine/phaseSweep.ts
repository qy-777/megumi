import {
  applyKnobValueToStructure,
  materializeStructureWithKnobs,
  scoreMetricsUnderObjective,
  simulateScenarioPolicies,
} from './mathCore';
import {
  ExposedKnobDef,
  ObjectiveConfig,
  RawPolicySimMetrics,
  ScenarioTemplate,
} from './types';

export interface RawSweep1DPoint {
  xVal: number;
  metricsByPolicy: RawPolicySimMetrics[];
}

export interface RawSweep2DGrid {
  xKnob: ExposedKnobDef;
  yKnob: ExposedKnobDef;
  xValues: number[];
  yValues: number[];
  // rawCells[yIdx][xIdx] holds RawPolicySimMetrics[] for ALL policies so Objective Mode switch is 0-ms!
  rawCells: RawPolicySimMetrics[][][];
}

export interface RenderedPhaseCell {
  xVal: number;
  yVal: number;
  winnerId: string;
  winnerName: string;
  winnerShort: string;
  winnerColor: string;
  winnerScore: number;
  winnerEV: number;
  winnerWinRate: number;
  winnerRuinRate: number;
  isDeadZoneStop: boolean;
}

export interface RenderedPhaseDiagram {
  xKnob: ExposedKnobDef;
  yKnob: ExposedKnobDef;
  xValues: number[];
  yValues: number[];
  cells: RenderedPhaseCell[][];
  legend: { id: string; name: string; color: string; count: number; pct: number }[];
}

export function runRaw1DSweep(
  tpl: ScenarioTemplate,
  xKnobKey: string,
  numPoints: number = 15,
  mcTrials: number = 1800
): { knob: ExposedKnobDef; points: RawSweep1DPoint[] } {
  const baseStruct = materializeStructureWithKnobs(tpl);
  const knob =
    tpl.exposedKnobs.knobs.find((k) => k.key === xKnobKey) || tpl.exposedKnobs.knobs[0];

  const points: RawSweep1DPoint[] = [];
  for (let i = 0; i < numPoints; i++) {
    const xVal = knob.min + (i / Math.max(1, numPoints - 1)) * (knob.max - knob.min);
    const mutStruct = applyKnobValueToStructure(baseStruct, knob.bindPath, xVal);
    const metricsByPolicy = simulateScenarioPolicies(
      mutStruct,
      tpl.policyPool,
      mcTrials,
      9000 + i * 31
    );
    points.push({ xVal, metricsByPolicy });
  }
  return { knob, points };
}

export function runRaw2DSweep(
  tpl: ScenarioTemplate,
  xKnobKey: string,
  yKnobKey: string,
  gridSize: number = 13,
  mcTrials: number = 1100
): RawSweep2DGrid {
  const baseStruct = materializeStructureWithKnobs(tpl);
  const xKnob =
    tpl.exposedKnobs.knobs.find((k) => k.key === xKnobKey) || tpl.exposedKnobs.knobs[0];
  const yKnob =
    tpl.exposedKnobs.knobs.find((k) => k.key === yKnobKey) ||
    tpl.exposedKnobs.knobs[Math.min(1, tpl.exposedKnobs.knobs.length - 1)];

  const xValues = Array.from(
    { length: gridSize },
    (_, i) => xKnob.min + (i / Math.max(1, gridSize - 1)) * (xKnob.max - xKnob.min)
  );
  const yValues = Array.from(
    { length: gridSize },
    (_, j) => yKnob.min + (j / Math.max(1, gridSize - 1)) * (yKnob.max - yKnob.min)
  );

  const rawCells: RawPolicySimMetrics[][][] = [];
  for (let yi = 0; yi < gridSize; yi++) {
    const row: RawPolicySimMetrics[][] = [];
    for (let xi = 0; xi < gridSize; xi++) {
      let mut = applyKnobValueToStructure(baseStruct, xKnob.bindPath, xValues[xi]);
      mut = applyKnobValueToStructure(mut, yKnob.bindPath, yValues[yi]);
      const metrics = simulateScenarioPolicies(
        mut,
        tpl.policyPool,
        mcTrials,
        50000 + yi * 137 + xi * 19
      );
      row.push(metrics);
    }
    rawCells.push(row);
  }

  return { xKnob, yKnob, xValues, yValues, rawCells };
}

/**
 * 零底层重算！基于同一份 RawSweep2DGrid 和当前 ObjectiveConfig (\lambda, \alpha) 瞬间派生相图领地
 */
export function project2DGridUnderObjective(
  rawGrid: RawSweep2DGrid,
  obj: ObjectiveConfig
): RenderedPhaseDiagram {
  const gy = rawGrid.yValues.length;
  const gx = rawGrid.xValues.length;
  const totalCells = gx * gy;

  const legendMap = new Map<string, { id: string; name: string; color: string; count: number }>();
  const cells: RenderedPhaseCell[][] = [];

  for (let yi = 0; yi < gy; yi++) {
    const row: RenderedPhaseCell[] = [];
    for (let xi = 0; xi < gx; xi++) {
      const list = rawGrid.rawCells[yi][xi];
      // Default fallback is __honest_stop (不入局/直接放弃)
      const stopEntry = list.find((m) => m.policyId === '__honest_stop') || list[list.length - 1];

      let best = stopEntry;
      let bestScore = scoreMetricsUnderObjective(stopEntry, obj).score;

      for (const m of list) {
        const { feasible, score } = scoreMetricsUnderObjective(m, obj);
        if (feasible && score > bestScore + 1e-5) {
          bestScore = score;
          best = m;
        }
      }

      const isStop = best.policyId === '__honest_stop';
      const prev = legendMap.get(best.policyId);
      if (prev) prev.count++;
      else {
        legendMap.set(best.policyId, {
          id: best.policyId,
          name: best.policyName,
          color: isStop ? '#475569' : best.color,
          count: 1,
        });
      }

      row.push({
        xVal: rawGrid.xValues[xi],
        yVal: rawGrid.yValues[yi],
        winnerId: best.policyId,
        winnerName: best.policyName,
        winnerShort: best.shortLabel,
        winnerColor: isStop ? '#475569' : best.color,
        winnerScore: bestScore,
        winnerEV: best.evLambda1,
        winnerWinRate: best.winRate,
        winnerRuinRate: best.ruinRate,
        isDeadZoneStop: isStop,
      });
    }
    cells.push(row);
  }

  const legend = Array.from(legendMap.values())
    .sort((a, b) => b.count - a.count)
    .map((item) => ({
      ...item,
      pct: (item.count / Math.max(1, totalCells)) * 100,
    }));

  return {
    xKnob: rawGrid.xKnob,
    yKnob: rawGrid.yKnob,
    xValues: rawGrid.xValues,
    yValues: rawGrid.yValues,
    cells,
    legend,
  };
}
