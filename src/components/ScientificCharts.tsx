import React, { useState } from 'react';
import { ObjectiveConfig } from '../engine/types';
import { scoreMetricsUnderObjective } from '../engine/mathCore';
import {
  RawSweep1DPoint,
  RenderedPhaseCell,
  RenderedPhaseDiagram,
} from '../engine/phaseSweep';

/**
 * 1D 敏感性相变曲线 (1D Sensitivity Phase Transition Curve)
 * 切换 Objective Mode (\lambda=1 EV / \lambda=0 WinRate / Safety \alpha) 时零重算即时重绘！
 */
export const Sensitivity1DChart: React.FC<{
  knobLabel: string;
  currentKnobVal: number;
  points: RawSweep1DPoint[];
  objective: ObjectiveConfig;
}> = ({ knobLabel, currentKnobVal, points, objective }) => {
  if (points.length === 0) return null;

  const W = 560;
  const H = 240;
  const padL = 48;
  const padR = 18;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const xMin = points[0].xVal;
  const xMax = points[points.length - 1].xVal;
  const xSpan = Math.max(1e-6, xMax - xMin);

  // Extract policy curves under active objective
  const samplePolicies = points[0].metricsByPolicy;
  const series = samplePolicies.map((meta) => {
    const coords: { xVal: number; score: number; feasible: boolean }[] = points.map((pt) => {
      const m = pt.metricsByPolicy.find((p) => p.policyId === meta.policyId) || meta;
      const { feasible, score } = scoreMetricsUnderObjective(m, objective);
      return { xVal: pt.xVal, score, feasible };
    });
    return {
      id: meta.policyId,
      name: meta.shortLabel || meta.policyName,
      color: meta.policyId === '__honest_stop' ? '#64748b' : meta.color,
      isStop: meta.policyId === '__honest_stop',
      coords,
    };
  });

  const finiteScores = series.flatMap((s) =>
    s.coords.filter((c) => c.feasible && Number.isFinite(c.score)).map((c) => c.score)
  );
  const yMin = Math.min(0, ...(finiteScores.length ? finiteScores : [0])) - 3;
  const yMax = Math.max(15, ...(finiteScores.length ? finiteScores : [20])) + 4;
  const ySpan = Math.max(1, yMax - yMin);

  const xOf = (v: number) => padL + ((v - xMin) / xSpan) * plotW;
  const yOf = (v: number) => padT + plotH - ((v - yMin) / ySpan) * plotH;

  const yUnit =
    objective.mode === 'win_rate' ||
    (objective.mode === 'safety' && objective.safetySecondary === 'win_rate')
      ? '%'
      : '';

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2 text-[11px]">
        {series.map((s) => (
          <span
            key={s.id}
            className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-slate-900/90 border border-slate-800 text-slate-300"
          >
            <span
              className="w-2.5 h-2.5 rounded-full"
              style={{ backgroundColor: s.color }}
            />
            {s.name}
          </span>
        ))}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto bg-slate-950/70 rounded-lg border border-slate-800"
      >
        {/* Horizontal Grid */}
        {[0, 0.25, 0.5, 0.75, 1].map((frac, idx) => {
          const val = yMin + frac * ySpan;
          const y = padT + plotH - frac * plotH;
          return (
            <g key={idx}>
              <line x1={padL} y1={y} x2={padL + plotW} y2={y} stroke="#1e293b" strokeWidth={1} />
              <text x={padL - 6} y={y + 3} fill="#94a3b8" fontSize="9.5" textAnchor="end">
                {val.toFixed(0)}
                {yUnit}
              </text>
            </g>
          );
        })}

        {/* Zero line */}
        {yMin <= 0 && yMax >= 0 && (
          <line
            x1={padL}
            y1={yOf(0)}
            x2={padL + plotW}
            y2={yOf(0)}
            stroke="#475569"
            strokeDasharray="4,3"
            strokeWidth={1.2}
          />
        )}

        {/* Current Knob Vertical Marker */}
        {currentKnobVal >= xMin && currentKnobVal <= xMax && (
          <g>
            <line
              x1={xOf(currentKnobVal)}
              y1={padT}
              x2={xOf(currentKnobVal)}
              y2={padT + plotH}
              stroke="#38bdf8"
              strokeDasharray="3,3"
              strokeWidth={1.3}
            />
            <text
              x={Math.min(W - 45, Math.max(padL + 10, xOf(currentKnobVal)))}
              y={padT + 10}
              fill="#38bdf8"
              fontSize="9"
              textAnchor="middle"
            >
              当前值
            </text>
          </g>
        )}

        {/* Curves */}
        {series.map((s) => {
          const validPts = s.coords.filter((c) => c.feasible && Number.isFinite(c.score));
          if (validPts.length === 0) return null;
          const poly = validPts
            .map((c) => `${xOf(c.xVal).toFixed(1)},${yOf(c.score).toFixed(1)}`)
            .join(' ');
          return (
            <g key={s.id}>
              <polyline
                fill="none"
                stroke={s.color}
                strokeWidth={s.isStop ? 1.6 : 2.4}
                strokeDasharray={s.isStop ? '4,3' : undefined}
                points={poly}
              />
              {validPts.map((c, idx) => (
                <circle
                  key={idx}
                  cx={xOf(c.xVal)}
                  cy={yOf(c.score)}
                  r={s.isStop ? 2 : 3}
                  fill={s.color}
                />
              ))}
            </g>
          );
        })}

        {/* X Axis Ticks */}
        {[0, 0.25, 0.5, 0.75, 1].map((frac, idx) => {
          const val = xMin + frac * xSpan;
          const x = padL + frac * plotW;
          return (
            <text key={idx} x={x} y={H - 17} fill="#94a3b8" fontSize="9.5" textAnchor="middle">
              {Math.abs(xSpan) <= 3 ? val.toFixed(2) : val.toFixed(0)}
            </text>
          );
        })}
        <text x={padL + plotW / 2} y={H - 4} fill="#cbd5e1" fontSize="10" textAnchor="middle">
          {knobLabel}
        </text>
      </svg>
    </div>
  );
};

/**
 * 2D 策略领地相图雷达 (2D Dominance Phase Diagram)
 * 必亏死区强制以深石板灰渲染为“不入局 / 直接放弃 (STOP)”，防模型幻觉！
 */
export const PhaseRadar2DChart: React.FC<{
  diagram: RenderedPhaseDiagram;
}> = ({ diagram }) => {
  const [hover, setHover] = useState<RenderedPhaseCell | null>(null);

  const gy = diagram.yValues.length;
  const gx = diagram.xValues.length;
  const W = 560;
  const H = 265;
  const padL = 52;
  const padR = 16;
  const padT = 12;
  const padB = 36;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const cellW = plotW / gx;
  const cellH = plotH / gy;

  return (
    <div className="space-y-2">
      {/* Territory Share Pills */}
      <div className="flex flex-wrap gap-1.5 text-[11px]">
        {diagram.legend.map((item) => (
          <span
            key={item.id}
            className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-slate-900/90 border border-slate-800 text-slate-200"
          >
            <span
              className="w-2.5 h-2.5 rounded-sm"
              style={{ backgroundColor: item.color }}
            />
            <span>{item.name}</span>
            <span className="text-slate-400 font-mono">{item.pct.toFixed(0)}%</span>
          </span>
        ))}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto bg-slate-950/70 rounded-lg border border-slate-800"
      >
        {diagram.cells.map((row, yi) =>
          row.map((cell, xi) => {
            const drawYi = gy - 1 - yi;
            const cx = padL + xi * cellW;
            const cy = padT + drawYi * cellH;
            return (
              <g
                key={`${xi}-${yi}`}
                onMouseEnter={() => setHover(cell)}
                onMouseLeave={() => setHover(null)}
                className="cursor-crosshair"
              >
                <rect
                  x={cx}
                  y={cy}
                  width={cellW + 0.4}
                  height={cellH + 0.4}
                  fill={cell.winnerColor}
                  fillOpacity={cell.isDeadZoneStop ? 0.55 : 0.85}
                  stroke="#0f172a"
                  strokeWidth={0.6}
                />
                {gx <= 14 && (
                  <text
                    x={cx + cellW / 2}
                    y={cy + cellH / 2 + 2.5}
                    fill={cell.isDeadZoneStop ? '#cbd5e1' : '#ffffff'}
                    fillOpacity={0.85}
                    fontSize="7.2"
                    textAnchor="middle"
                    fontFamily="monospace"
                  >
                    {cell.isDeadZoneStop
                      ? 'STOP'
                      : `${cell.winnerScore >= 0 ? '+' : ''}${cell.winnerScore.toFixed(0)}`}
                  </text>
                )}
              </g>
            );
          })
        )}

        {/* Y Ticks */}
        {[0, Math.floor(gy / 2), gy - 1].map((yi) => {
          const val = diagram.yValues[yi];
          const cy = padT + (gy - 1 - yi) * cellH + cellH / 2;
          return (
            <text key={yi} x={padL - 6} y={cy + 3} fill="#94a3b8" fontSize="9.5" textAnchor="end">
              {Math.abs(diagram.yKnob.max - diagram.yKnob.min) <= 3
                ? val.toFixed(2)
                : val.toFixed(0)}
            </text>
          );
        })}

        {/* X Ticks */}
        {[0, Math.floor(gx / 2), gx - 1].map((xi) => {
          const val = diagram.xValues[xi];
          const cx = padL + xi * cellW + cellW / 2;
          return (
            <text key={xi} x={cx} y={H - 17} fill="#94a3b8" fontSize="9.5" textAnchor="middle">
              {Math.abs(diagram.xKnob.max - diagram.xKnob.min) <= 3
                ? val.toFixed(2)
                : val.toFixed(0)}
            </text>
          );
        })}

        <text x={padL + plotW / 2} y={H - 3} fill="#cbd5e1" fontSize="10" textAnchor="middle">
          {diagram.xKnob.label}
        </text>
        <text
          x={13}
          y={padT + plotH / 2}
          fill="#cbd5e1"
          fontSize="10"
          textAnchor="middle"
          transform={`rotate(-90, 13, ${padT + plotH / 2})`}
        >
          {diagram.yKnob.label}
        </text>
      </svg>

      {/* Hover Inspector Bar */}
      <div className="h-7 px-3 rounded bg-slate-900/90 border border-slate-800 text-[11px] flex items-center justify-between">
        {hover ? (
          <>
            <span className="font-mono text-slate-300">
              ({hover.xVal.toFixed(2)}, {hover.yVal.toFixed(2)})
            </span>
            <span className="font-semibold text-white">胜出：{hover.winnerName}</span>
            <span className="font-mono text-emerald-400">
              EV={hover.winnerEV >= 0 ? '+' : ''}
              {hover.winnerEV.toFixed(1)} | 胜率={(hover.winnerWinRate * 100).toFixed(1)}% | 翻车=
              {(hover.winnerRuinRate * 100).toFixed(1)}%
            </span>
          </>
        ) : (
          <span className="text-slate-500">
            鼠标悬停相图网格可查看任意参数点上的胜出策略、期望收益(EV)、成功率与翻车率
          </span>
        )}
      </div>
    </div>
  );
};
