import React, { useMemo, useState } from 'react';
import { runEpisode } from '../core/engine';
import { ScenarioConfig } from '../core/types';

interface MegumiInsightsPanelProps {
  buildCurrentScenario: () => ScenarioConfig;
  policyCodes: { code: string; name: string; policyFn: ScenarioConfig['agents'][0]['policyFn'] }[];
}

const ABLATION_DATA = [
  { id: 'NO PENETRAT', label: '关闭分渠道穿透 (δ_k=0)', winRate: 1.87, delta: -61.4, note: '第一大正杠杆：纯浅聊无法穿透三段噪声' },
  { id: 'NO BAYESINV', label: '关闭贝叶斯反演 (朴素直读)', winRate: 11.04, delta: 128.1, note: '警示性发现：紧预算下固定阈值过度保守' },
  { id: 'NO PLAYER_A OUT', label: '关闭主角表达失真 (M_out=I)', winRate: 6.20, delta: 28.1, note: '验证前级表达清晰度 β_out 的核心价值' },
  { id: 'NO RIVALS', label: '移除情敌竞争 (无竞品)', winRate: 5.95, delta: 22.9, note: '竞争压力显著压缩修炼与试错时间窗' },
  { id: 'LOW DECODER', label: '降低目标解码力 (β_in=1.2)', winRate: 4.13, delta: -14.6, note: '接收端钝感显著拉低转化率' },
  { id: 'NO FATIGUE', label: '关闭全员对称疲劳核', winRate: 5.27, delta: 8.8, note: '精力耗竭带来的表达/解码衰减具可观测拖累' },
  { id: 'NO BASE', label: '关闭环境底噪 (M_base=I)', winRate: 4.52, delta: -6.6, note: '无底噪环境同步加速情敌收敛' },
  { id: 'NO FLAT BIAS', label: '关闭低调偏置 (h_idle=0)', winRate: 5.01, delta: 3.6, note: '平淡回复假阴性税' },
];

const KAPPA_POINTS = [
  { k: 1.0, win: 0.0, strat: 'W (0.0%)' },
  { k: 1.5, win: 7.7, strat: 'F (7.7%)' },
  { k: 2.0, win: 30.9, strat: 'S (30.9%)' },
];

const RHO_POINTS = [
  { rho: 0.2, win: 9.8, strat: 'F (9.8%)' },
  { rho: 0.4, win: 7.7, strat: 'F (7.7%)' },
  { rho: 0.6, win: 6.7, strat: 'D (6.7%)' },
];

export const MegumiInsightsPanel: React.FC<MegumiInsightsPanelProps> = ({
  buildCurrentScenario,
  policyCodes,
}) => {
  const [activeTab, setActiveTab] = useState<'replay' | 'ablation' | 'kappa'>('replay');
  const [seed, setSeed] = useState<number>(20261214);
  const [selectedCode, setSelectedCode] = useState<string>(policyCodes[1]?.code ?? policyCodes[0]?.code ?? 'S');

  const replayResult = useMemo(() => {
    try {
      const sc = buildCurrentScenario();
      const chosenPolicy = policyCodes.find((p) => p.code === selectedCode) ?? policyCodes[0];
      if (chosenPolicy && sc.agents[0]) {
        sc.agents[0].policyFn = chosenPolicy.policyFn;
      }
      const res = runEpisode(sc, seed);
      const actionMap = new Map<number, string>();
      for (const act of sc.agents[0]?.actionSpace ?? []) {
        actionMap.set(act.index, act.name || act.id);
      }
      const focalOutcome = res.settlements['player_A'] ?? Object.values(res.settlements)[0];
      return { res, actionMap, focalOutcome, error: null as string | null };
    } catch (e) {
      return { res: null, actionMap: new Map<number, string>(), focalOutcome: null, error: String(e) };
    }
  }, [buildCurrentScenario, policyCodes, selectedCode, seed]);

  return (
    <div style={{
      marginTop: 16,
      background: '#ffffff',
      border: '1px solid #e2e8f0',
      borderRadius: 12,
      padding: 16,
      boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: '#0f172a' }}>
            MEGUMI 论文核心洞察与单局动态回放
          </h3>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
            直观观察三段噪声失真过程、全系统 8 维正交消融杠杆与精力预算相变曲线（DOI: 10.5281/zenodo.25178089）
          </div>
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {([
            ['replay', '🎬 单局过程回放'],
            ['ablation', '📊 8 维正交消融图'],
            ['kappa', '📈 精力 κ 相变曲线'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setActiveTab(key)}
              style={{
                padding: '6px 12px',
                borderRadius: 8,
                border: activeTab === key ? '1px solid #2563eb' : '1px solid #cbd5e1',
                background: activeTab === key ? '#eff6ff' : '#f8fafc',
                color: activeTab === key ? '#1d4ed8' : '#334155',
                fontSize: 12,
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {activeTab === 'replay' && (
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
            <label style={{ fontSize: 12, color: '#334155', fontWeight: 600 }}>
              测试策略：
              <select
                value={selectedCode}
                onChange={(e) => setSelectedCode(e.target.value)}
                style={{ marginLeft: 6, padding: '4px 8px', borderRadius: 6, border: '1px solid #cbd5e1', fontSize: 12 }}
              >
                {policyCodes.map((p) => (
                  <option key={p.code} value={p.code}>{p.code} — {p.name}</option>
                ))}
              </select>
            </label>
            <button
              onClick={() => setSeed((s) => s + 137)}
              style={{
                padding: '5px 12px',
                borderRadius: 6,
                border: '1px solid #0284c7',
                background: '#0ea5e9',
                color: '#fff',
                fontSize: 12,
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              🎲 抽取新一局 (Seed #{seed})
            </button>
            {replayResult.focalOutcome && (
              <span style={{
                padding: '4px 10px',
                borderRadius: 999,
                fontSize: 12,
                fontWeight: 700,
                background: replayResult.focalOutcome.success ? '#dcfce7' : replayResult.focalOutcome.ruined ? '#fee2e2' : '#f1f5f9',
                color: replayResult.focalOutcome.success ? '#166534' : replayResult.focalOutcome.ruined ? '#991b1b' : '#475569',
              }}>
                {replayResult.focalOutcome.success
                  ? '✅ 成功牵手且真实契合'
                  : replayResult.focalOutcome.ruinReason || '未达成（时间/预算耗尽或错过）'}
                {' · '}效用 {replayResult.focalOutcome.utility.toFixed(1)}
              </span>
            )}
          </div>

          {replayResult.error ? (
            <div style={{ color: '#dc2626', fontSize: 12 }}>回放异常：{replayResult.error}</div>
          ) : (
            <div style={{ maxHeight: 280, overflowY: 'auto', border: '1px solid #e2e8f0', borderRadius: 8 }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead style={{ background: '#f8fafc', position: 'sticky', top: 0 }}>
                  <tr>
                    <th style={{ padding: '6px 8px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>回合</th>
                    <th style={{ padding: '6px 8px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>交互方向</th>
                    <th style={{ padding: '6px 8px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>真实意图 x</th>
                    <th style={{ padding: '6px 8px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>三段噪声后观测 x̂</th>
                    <th style={{ padding: '6px 8px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>信道状态</th>
                  </tr>
                </thead>
                <tbody>
                  {(replayResult.res?.fullHistory ?? []).slice(0, 40).map((rec, idx) => {
                    const distorted = rec.intendedActionIdx !== rec.observedActionIdx;
                    const xName = replayResult.actionMap.get(rec.intendedActionIdx) ?? `#${rec.intendedActionIdx}`;
                    const xHatName = replayResult.actionMap.get(rec.observedActionIdx) ?? `#${rec.observedActionIdx}`;
                    return (
                      <tr key={idx} style={{ background: distorted ? '#fffbeb' : '#ffffff', borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '5px 8px', color: '#64748b' }}>t={rec.round}</td>
                        <td style={{ padding: '5px 8px', fontFamily: 'monospace' }}>{rec.fromId} → {rec.toId}</td>
                        <td style={{ padding: '5px 8px' }}>{xName}</td>
                        <td style={{ padding: '5px 8px', fontWeight: distorted ? 700 : 400, color: distorted ? '#b45309' : '#0f172a' }}>
                          {xHatName}
                        </td>
                        <td style={{ padding: '5px 8px' }}>
                          {distorted ? (
                            <span style={{ color: '#d97706', fontWeight: 600 }}>⚠️ 发生失真</span>
                          ) : (
                            <span style={{ color: '#059669' }}>✓ 准确送达</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                  {(replayResult.res?.fullHistory ?? []).length === 0 && (
                    <tr>
                      <td colSpan={5} style={{ padding: 14, textAlign: 'center', color: '#64748b' }}>
                        当前策略选择了零成本直接撤退（无交互记录）。
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'ablation' && (
        <div>
          <div style={{ fontSize: 12, color: '#475569', marginBottom: 10 }}>
            基准完整模型平均最高胜率：<strong>4.84%</strong>（25 格点均值，300 MC/格点，`npm run reproduce` 确定性复现）。
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {ABLATION_DATA.map((row) => {
              const isPos = row.delta >= 0;
              const widthPct = Math.min(100, Math.abs(row.delta) / 1.3);
              return (
                <div key={row.id} style={{ display: 'grid', gridTemplateColumns: '210px 1fr 220px', gap: 10, alignItems: 'center', fontSize: 12 }}>
                  <div style={{ fontWeight: 600, color: '#1e293b' }}>{row.label}</div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <div style={{ flex: 1, height: 14, background: '#f1f5f9', borderRadius: 7, overflow: 'hidden' }}>
                      <div style={{
                        width: `${widthPct}%`,
                        height: '100%',
                        background: isPos ? '#f59e0b' : '#2563eb',
                        borderRadius: 7,
                      }} />
                    </div>
                    <span style={{ width: 64, textAlign: 'right', fontWeight: 700, color: isPos ? '#b45309' : '#1d4ed8' }}>
                      {isPos ? `+${row.delta}%` : `${row.delta}%`}
                    </span>
                  </div>
                  <div style={{ fontSize: 11, color: '#64748b' }}>{row.note}</div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {activeTab === 'kappa' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
          <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: 12 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a', marginBottom: 8 }}>
              精力预算倍率 κ 相变曲线（Group 3A, 1000 MC）
            </div>
            <svg viewBox="0 0 320 150" style={{ width: '100%', height: 150 }}>
              <line x1="40" y1="120" x2="290" y2="120" stroke="#cbd5e1" strokeWidth="1" />
              <line x1="40" y1="20" x2="40" y2="120" stroke="#cbd5e1" strokeWidth="1" />
              <polyline
                fill="none"
                stroke="#0891b2"
                strokeWidth="3"
                points="60,120 165,97 270,27"
              />
              {KAPPA_POINTS.map((p, i) => {
                const cx = 60 + i * 105;
                const cy = 120 - (p.win / 33) * 100;
                return (
                  <g key={p.k}>
                    <circle cx={cx} cy={cy} r="5" fill="#0891b2" />
                    <text x={cx} y={cy - 10} textAnchor="middle" fontSize="11" fontWeight="700" fill="#0f172a">{p.strat}</text>
                    <text x={cx} y="138" textAnchor="middle" fontSize="11" fill="#64748b">κ={p.k.toFixed(1)}</text>
                  </g>
                );
              })}
            </svg>
            <div style={{ fontSize: 11, color: '#475569' }}>
              κ=1.5 → 2.0 触发剧烈相变，两阶段漏斗 S 胜率跃升近 4 倍（7.7% → 30.9%）。
            </div>
          </div>

          <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: 12 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a', marginBottom: 8 }}>
              语义相似度耦合 ρ₀ 稳健性曲线（Group 3B, 1000 MC）
            </div>
            <svg viewBox="0 0 320 150" style={{ width: '100%', height: 150 }}>
              <line x1="40" y1="120" x2="290" y2="120" stroke="#cbd5e1" strokeWidth="1" />
              <line x1="40" y1="20" x2="40" y2="120" stroke="#cbd5e1" strokeWidth="1" />
              <polyline
                fill="none"
                stroke="#7c3aed"
                strokeWidth="3"
                points="60,38 165,56 270,64"
              />
              {RHO_POINTS.map((p, i) => {
                const cx = 60 + i * 105;
                const cy = 120 - (p.win / 12) * 100;
                return (
                  <g key={p.rho}>
                    <circle cx={cx} cy={cy} r="5" fill="#7c3aed" />
                    <text x={cx} y={cy - 10} textAnchor="middle" fontSize="11" fontWeight="700" fill="#0f172a">{p.strat}</text>
                    <text x={cx} y="138" textAnchor="middle" fontSize="11" fill="#64748b">ρ₀={p.rho.toFixed(1)}</text>
                  </g>
                );
              })}
            </svg>
            <div style={{ fontSize: 11, color: '#475569' }}>
              随语义混淆度 ρ₀ 增大呈平滑单调衰减（9.8% → 7.7% → 6.7%），结论对基准常量稳健。
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
