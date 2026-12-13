import React, { useState } from 'react';
import {
  X,
  Plus,
  Trash2,
  Code2,
  Users,
  Zap,
  Grid,
  ShieldCheck,
  Play,
  CopyPlus,
} from 'lucide-react';
import {
  DiscreteActionDef,
  EntityDef,
  PolicyDefinition,
  RuleConditionRow,
  ScenarioTemplate,
} from '../engine/types';
import { compilePolicyToFunction, normalizeRow3 } from '../engine/mathCore';

type StudioTab = 'entities' | 'actions' | 'distortion' | 'utility' | 'policy_studio';

export const AdvancedStudioModal: React.FC<{
  template: ScenarioTemplate;
  onApply: (updated: ScenarioTemplate) => void;
  onSaveAsNew: (newTpl: ScenarioTemplate) => void;
  onClose: () => void;
}> = ({ template, onApply, onSaveAsNew, onClose }) => {
  const [draft, setDraft] = useState<ScenarioTemplate>(() => structuredClone(template));
  const [tab, setTab] = useState<StudioTab>('entities');
  const [jsTestMsg, setJsTestMsg] = useState<string>('');

  const mutate = (fn: (d: ScenarioTemplate) => void) => {
    const next = structuredClone(draft);
    fn(next);
    setDraft(next);
  };

  const struct = draft.templateStructure;

  // --- Adders ---
  const addEntity = () => {
    mutate((d) => {
      const idx = d.templateStructure.entities.length + 1;
      const newEnt: EntityDef = {
        id: `ent_${Date.now().toString().slice(-4)}`,
        name: `候选实体 #${idx}`,
        priorP0: 0.30,
        etaHuman: 0.0,
        rewardU: 90,
        falseCommitLoss: 0,
      };
      d.templateStructure.entities.push(newEnt);
    });
  };

  const addAction = () => {
    mutate((d) => {
      const newAct: DiscreteActionDef = {
        id: `a_act_${Date.now().toString().slice(-3)}`,
        name: '新探测动作',
        kind: 'probe',
        cost: 8,
        deltaPenetration: 0.25,
      };
      d.templateStructure.actions.push(newAct);
    });
  };

  const addRulePolicy = () => {
    const colors = ['#ec4899', '#06b6d4', '#a855f7', '#84cc16', '#f97316'];
    const probeId = struct.actions.find((a) => a.kind === 'probe')?.id || 'STOP';
    const commitId = struct.actions.find((a) => a.kind === 'commit')?.id || 'STOP';
    mutate((d) => {
      const newPol: PolicyDefinition = {
        id: `pol_rule_${Date.now().toString().slice(-4)}`,
        name: `低代码规则策略 #${d.policyPool.length + 1}`,
        shortLabel: `规则策略#${d.policyPool.length + 1}`,
        color: colors[d.policyPool.length % colors.length],
        enabled: true,
        sourceType: 'rule_chain',
        rules: [
          {
            id: 'r1',
            metric: 'max_belief',
            operator: '>=',
            threshold: 0.55,
            targetSelector: 'highest_belief',
            actionId: commitId,
          },
          {
            id: 'r2',
            metric: 'fail_streak',
            operator: '<=',
            threshold: 0,
            targetSelector: 'lowest_eta',
            actionId: probeId,
          },
        ],
      };
      d.policyPool.push(newPol);
    });
  };

  const addJsPolicy = () => {
    const colors = ['#14b8a6', '#f43f5e', '#eab308', '#8b5cf6'];
    const probeId = struct.actions.find((a) => a.kind === 'probe')?.id || 'STOP';
    const commitId = struct.actions.find((a) => a.kind === 'commit')?.id || 'STOP';
    const defaultCode = `// 标准签名: (state, context) => ({ targetId, actionId })
// state.beliefs[i]: 各实体当前后验信念, state.budgetRem: 剩余预算, state.t: 当前轮次
// context.entities[i].eta: 有符号人噪, context.entities[i].rewardU: 实体价值
let bestIdx = -1;
let bestScore = -1;
for (let i = 0; i < context.entities.length; i++) {
  const ent = context.entities[i];
  if (state.lockedIds.includes(ent.id)) continue;
  // 自定义启发式评分：用期望价值扣减人噪惩罚
  const score = state.beliefs[i] * ent.rewardU - 25 * Math.max(0, ent.eta);
  if (score > bestScore) {
    bestScore = score;
    bestIdx = i;
  }
}
if (bestIdx < 0) return { targetId: '', actionId: 'STOP' };
const target = context.entities[bestIdx];
if (state.beliefs[bestIdx] >= 0.55) {
  return { targetId: target.id, actionId: '${commitId}' };
}
if (state.beliefs[bestIdx] < 0.16 || state.t === context.T) {
  return { targetId: '', actionId: 'STOP' };
}
return { targetId: target.id, actionId: '${probeId}' };`;

    mutate((d) => {
      const newPol: PolicyDefinition = {
        id: `pol_js_${Date.now().toString().slice(-4)}`,
        name: `自定义JS函数策略 #${d.policyPool.length + 1}`,
        shortLabel: `JS函数#${d.policyPool.length + 1}`,
        color: colors[d.policyPool.length % colors.length],
        enabled: true,
        sourceType: 'js_function',
        jsCode: defaultCode,
      };
      d.policyPool.push(newPol);
    });
  };

  const validateJsPolicy = (pol: PolicyDefinition) => {
    const res = compilePolicyToFunction(pol, struct);
    if (res.compileError) {
      setJsTestMsg(`语法校验失败: ${res.compileError}`);
      return;
    }
    const dummyOut = res.fn(
      {
        t: 1,
        beliefs: struct.entities.map((e) => e.priorP0),
        budgetRem: struct.budgetMax,
        lockedIds: [],
        probedCounts: struct.entities.map(() => 0),
        posCounts: struct.entities.map(() => 0),
        negOrAmbStreaks: struct.entities.map(() => 0),
        lastObsByEntity: struct.entities.map(() => null),
      },
      {
        T: struct.horizonT,
        uWin: struct.uWinAnchor,
        epsBase: struct.epsBase,
        entities: struct.entities.map((e) => ({
          id: e.id,
          name: e.name,
          eta: e.etaHuman,
          rewardU: e.rewardU,
          priorP0: e.priorP0,
          groupId: e.groupId,
        })),
        actions: struct.actions.map((a) => ({
          id: a.id,
          name: a.name,
          kind: a.kind,
          cost: a.cost,
          delta: a.deltaPenetration,
        })),
      }
    );
    setJsTestMsg(
      `编译通过！t=1 试运行输出 => { targetId: "${dummyOut.targetId}", actionId: "${dummyOut.actionId}" }`
    );
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-6">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-5xl w-full max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
        {/* Top Modal Header */}
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between bg-slate-950/80">
          <div>
            <h2 className="text-base font-bold text-white">
              高级建模工作台 & 策略工厂 (Template Structure & Policy Studio)
            </h2>
            <p className="text-xs text-slate-400">
              直接编辑底层 template_structure (N≥1 实体、成本穿透 δ(C)、失真矩阵 D) 与可编程纯函数策略
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 5 Modular Sub-Panels Navigation */}
        <div className="flex flex-wrap border-b border-slate-800 bg-slate-950/40 px-4 text-xs font-medium">
          {(
            [
              ['entities', '1. 实体与分组 (N & E_g)', Users],
              ['actions', '2. 动作与成本穿透 C/δ', Zap],
              ['distortion', '3. 失真结构矩阵 D', Grid],
              ['utility', '4. 效用与多元预算/溢出', ShieldCheck],
              ['policy_studio', '5. 策略工厂 (Policy Studio)', Code2],
            ] as const
          ).map(([key, label, Icon]) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`py-3 px-3.5 flex items-center gap-1.5 border-b-2 transition ${
                tab === key
                  ? 'border-indigo-500 text-indigo-400 bg-slate-900/70'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        {/* Panel Body */}
        <div className="p-5 overflow-y-auto flex-1 space-y-4 text-xs">
          {/* PANEL 1: ENTITIES & GROUPS */}
          {tab === 'entities' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-white">
                  星型交互候选实体列表 (当前 N = {struct.entities.length}，支持定理 3 线性解耦)
                </span>
                <button
                  onClick={addEntity}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> 新增候选实体
                </button>
              </div>

              <div className="space-y-2">
                {struct.entities.map((ent, idx) => (
                  <div
                    key={ent.id}
                    className="grid grid-cols-12 gap-2 items-center p-3 rounded-lg bg-slate-950/70 border border-slate-800"
                  >
                    <div className="col-span-3">
                      <label className="text-[10px] text-slate-400 block">实体名称</label>
                      <input
                        value={ent.name}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.entities[idx].name = e.target.value;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-slate-100"
                      />
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">先验 P₀(s₁)</label>
                      <input
                        type="number"
                        step="0.05"
                        min={0.01}
                        max={0.99}
                        value={ent.priorP0}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.entities[idx].priorP0 =
                              parseFloat(e.target.value) || 0.2;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-emerald-400"
                      />
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">
                        有符号人噪 η (-降/+增)
                      </label>
                      <input
                        type="number"
                        step="0.05"
                        min={-0.8}
                        max={0.8}
                        value={ent.etaHuman}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.entities[idx].etaHuman =
                              parseFloat(e.target.value) || 0;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-amber-300"
                      />
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">匹配回报 U</label>
                      <input
                        type="number"
                        value={ent.rewardU}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.entities[idx].rewardU =
                              parseFloat(e.target.value) || 100;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-sky-300"
                      />
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">所属派系组 ID</label>
                      <input
                        placeholder="无 (独立)"
                        value={ent.groupId || ''}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.entities[idx].groupId =
                              e.target.value || undefined;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-slate-300"
                      />
                    </div>
                    <div className="col-span-1 flex justify-end pt-3">
                      {struct.entities.length > 1 && (
                        <button
                          onClick={() =>
                            mutate((d) => {
                              d.templateStructure.entities.splice(idx, 1);
                            })
                          }
                          className="text-slate-500 hover:text-rose-400"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* PANEL 2: ACTIONS & COST PENETRATION */}
          {tab === 'actions' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-sm font-semibold text-white">
                    离散动作集 A 与客观成本穿透量 δ(C(a))
                  </span>
                  <p className="text-[11px] text-slate-400">
                    有效噪声公式：ε_eff = clip(ε_base + η_human - δ(C(a)), ε_min, ε_max)
                  </p>
                </div>
                <button
                  onClick={addAction}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> 新增离散动作
                </button>
              </div>

              <div className="space-y-2">
                {struct.actions.map((act, idx) => (
                  <div
                    key={act.id}
                    className="grid grid-cols-12 gap-2.5 items-center p-3 rounded-lg bg-slate-950/70 border border-slate-800"
                  >
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">动作 ID</label>
                      <input
                        value={act.id}
                        disabled={act.kind === 'stop'}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.actions[idx].id = e.target.value;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-800 rounded px-2 py-1 font-mono text-slate-300"
                      />
                    </div>
                    <div className="col-span-4">
                      <label className="text-[10px] text-slate-400 block">动作名称</label>
                      <input
                        value={act.name}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.actions[idx].name = e.target.value;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-slate-100"
                      />
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">动作类别</label>
                      <select
                        value={act.kind}
                        disabled={act.id === 'STOP'}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.actions[idx].kind =
                              e.target.value as DiscreteActionDef['kind'];
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-indigo-300"
                      >
                        <option value="probe">probe (探测消歧)</option>
                        <option value="commit">commit (重仓锁定)</option>
                        <option value="stop">stop (止损终止)</option>
                      </select>
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">
                        无量纲成本 C(a)
                      </label>
                      <input
                        type="number"
                        min={0}
                        step={1}
                        disabled={act.kind === 'stop'}
                        value={act.cost}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.actions[idx].cost =
                              Math.max(0, parseFloat(e.target.value) || 0);
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-rose-400"
                      />
                    </div>
                    <div className="col-span-2 flex items-center gap-1">
                      <div className="flex-1">
                        <label className="text-[10px] text-slate-400 block">穿透量 δ(C)</label>
                        <input
                          type="number"
                          step="0.05"
                          min={0}
                          max={0.95}
                          disabled={act.kind !== 'probe'}
                          value={act.deltaPenetration}
                          onChange={(e) =>
                            mutate((d) => {
                              d.templateStructure.actions[idx].deltaPenetration =
                                Math.max(0, parseFloat(e.target.value) || 0);
                            })
                          }
                          className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-emerald-400"
                        />
                      </div>
                      {act.kind !== 'stop' && struct.actions.length > 2 && (
                        <button
                          onClick={() =>
                            mutate((d) => {
                              d.templateStructure.actions.splice(idx, 1);
                            })
                          }
                          className="pt-4 text-slate-500 hover:text-rose-400"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* PANEL 3: DISTORTION MATRIX D */}
          {tab === 'distortion' && (
            <div className="space-y-4">
              <div>
                <h3 className="text-sm font-semibold text-white">
                  3×3 典型失真结构矩阵 D (行自动归一化)
                </h3>
                <p className="text-[11px] text-slate-400">
                  M_eff = (1 - ε_eff)·I + ε_eff·D。行 0 为真匹配态 s₁ 发生失真时的去向分布（高 D[0][2] 代表假阴性冷淡）；行 2 为非匹配态 s₀ 发生失真时的去向分布（高 D[2][0] 代表假阳性客套混入）。
                </p>
              </div>

              <div className="bg-slate-950/80 p-4 rounded-xl border border-slate-800 max-w-xl">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="py-2 text-left">基准信号 \ 失真后落入桶</th>
                      {struct.obsBuckets.map((bName, cIdx) => (
                        <th key={cIdx} className="py-2 px-2 text-center">
                          {bName}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {['行 0 (真 s₁ 推进基准)', '行 1 (模糊中性基准)', '行 2 (真 s₀ 拒绝基准)'].map(
                      (rLabel, rIdx) => (
                        <tr key={rIdx} className="border-b border-slate-800/50">
                          <td className="py-2.5 pr-3 font-medium text-slate-200">{rLabel}</td>
                          {[0, 1, 2].map((cIdx) => (
                            <td key={cIdx} className="p-1.5 text-center">
                              <input
                                type="number"
                                step="0.05"
                                min={0}
                                max={1}
                                value={Number((struct.distortionD[rIdx]?.[cIdx] ?? 0.33).toFixed(2))}
                                onChange={(e) => {
                                  const v = Math.max(0, parseFloat(e.target.value) || 0);
                                  mutate((d) => {
                                    const row = [...(d.templateStructure.distortionD[rIdx] || [0.2, 0.6, 0.2])];
                                    row[cIdx] = v;
                                    d.templateStructure.distortionD[rIdx] = normalizeRow3(row);
                                  });
                                }}
                                className="w-20 bg-slate-900 border border-slate-700 rounded px-2 py-1 text-center font-mono text-amber-300"
                              />
                            </td>
                          ))}
                        </tr>
                      )
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* PANEL 4: UTILITY, MULTI-BUDGETS & SPILLOVER */}
          {tab === 'utility' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="bg-slate-950/70 p-4 rounded-xl border border-slate-800 space-y-3">
                <h3 className="text-sm font-semibold text-white">全局轮次、总预算与排他规则</h3>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-slate-400 block mb-1">规划轮次上限 T</label>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      value={struct.horizonT}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.horizonT = Math.max(1, parseInt(e.target.value) || 1);
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono"
                    />
                  </div>
                  <div>
                    <label className="text-slate-400 block mb-1">综合预算上限 B_max</label>
                    <input
                      type="number"
                      min={5}
                      value={struct.budgetMax}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.budgetMax = Math.max(1, parseFloat(e.target.value) || 30);
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono"
                    />
                  </div>
                  <div>
                    <label className="text-slate-400 block mb-1">环境底噪 ε_base</label>
                    <input
                      type="number"
                      step="0.05"
                      min={0}
                      max={0.95}
                      value={struct.epsBase}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.epsBase = parseFloat(e.target.value) || 0;
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono"
                    />
                  </div>
                  <div>
                    <label className="text-slate-400 block mb-1">排他获胜名额上限</label>
                    <input
                      type="number"
                      min={1}
                      max={10}
                      value={struct.utilityRules.maxWinners}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.utilityRules.maxWinners = Math.max(
                            1,
                            parseInt(e.target.value) || 1
                          );
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono"
                    />
                  </div>
                </div>
              </div>

              <div className="bg-slate-950/70 p-4 rounded-xl border border-slate-800 space-y-3">
                <h3 className="text-sm font-semibold text-white">翻车判定 (Ruin) 与 z_t 溢出惩罚</h3>
                <div className="space-y-2.5">
                  <label className="flex items-center gap-2 text-slate-200 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={struct.utilityRules.ruinOnFalseCommit}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.utilityRules.ruinOnFalseCommit = e.target.checked;
                        })
                      }
                      className="accent-indigo-500"
                    />
                    <span>对非匹配态 s₀ 错误执行重仓锁定 (commit) 直接判定为翻车 (Ruin)</span>
                  </label>
                  <div>
                    <label className="text-slate-400 block mb-1">净收益翻车红线阈值 (≤ 该负值计为 Ruin)</label>
                    <input
                      type="number"
                      value={struct.utilityRules.ruinNetThreshold}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.utilityRules.ruinNetThreshold =
                            parseFloat(e.target.value) || -30;
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono text-rose-400"
                    />
                  </div>
                  <div>
                    <label className="text-slate-400 block mb-1">跨派系摇摆/排他溢出惩罚系数 (z_t)</label>
                    <input
                      type="number"
                      value={struct.utilityRules.spilloverPenalty}
                      onChange={(e) =>
                        mutate((d) => {
                          d.templateStructure.utilityRules.spilloverPenalty =
                            parseFloat(e.target.value) || 0;
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono text-amber-300"
                    />
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* PANEL 5: POLICY STUDIO (Rule Builder & Custom JS Function) */}
          {tab === 'policy_studio' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    策略工厂 (Policy-as-Template & Policy-as-Function)
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    所有策略统一编译为纯函数 <code className="text-indigo-300">policyFn(state, context) =&gt; {'{ targetId, actionId }'}</code> 同台争夺相图领地
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={addRulePolicy}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-indigo-500/30 flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> 新增低代码规则策略
                  </button>
                  <button
                    onClick={addJsPolicy}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                  >
                    <Code2 className="w-3.5 h-3.5" /> 新增自定义 JS 函数策略
                  </button>
                </div>
              </div>

              {jsTestMsg && (
                <div className="px-3 py-2 rounded-lg bg-slate-950 border border-emerald-500/40 text-emerald-300 font-mono text-[11px]">
                  {jsTestMsg}
                </div>
              )}

              <div className="space-y-3">
                {draft.policyPool.map((pol, pIdx) => (
                  <div
                    key={pol.id}
                    className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-1">
                        <input
                          type="color"
                          value={pol.color}
                          onChange={(e) =>
                            mutate((d) => {
                              d.policyPool[pIdx].color = e.target.value;
                            })
                          }
                          className="w-5 h-5 rounded bg-transparent cursor-pointer"
                        />
                        <input
                          value={pol.name}
                          onChange={(e) =>
                            mutate((d) => {
                              d.policyPool[pIdx].name = e.target.value;
                              d.policyPool[pIdx].shortLabel = e.target.value.slice(0, 10);
                            })
                          }
                          className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-medium w-72"
                        />
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-[10px] font-mono text-indigo-300">
                          {pol.sourceType}
                        </span>
                      </div>

                      <div className="flex items-center gap-2">
                        {pol.sourceType === 'js_function' && (
                          <button
                            onClick={() => validateJsPolicy(pol)}
                            className="px-2.5 py-1 rounded bg-emerald-600/20 border border-emerald-500/40 text-emerald-300 hover:bg-emerald-600/30 flex items-center gap-1"
                          >
                            <Play className="w-3 h-3" /> 校验并试跑函数
                          </button>
                        )}
                        {draft.policyPool.length > 1 && (
                          <button
                            onClick={() =>
                              mutate((d) => {
                                d.policyPool.splice(pIdx, 1);
                              })
                            }
                            className="text-slate-500 hover:text-rose-400"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Built-in Template Parameters */}
                    {pol.sourceType === 'template' && (
                      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px]">
                        <div>
                          <span className="text-slate-400 block">模板内核</span>
                          <select
                            value={pol.templateKey}
                            onChange={(e) =>
                              mutate((d) => {
                                d.policyPool[pIdx].templateKey =
                                  e.target.value as PolicyDefinition['templateKey'];
                              })
                            }
                            className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                          >
                            <option value="low_cost_tau">阈值试探 (low_cost_tau)</option>
                            <option value="high_cost_penetrate">高成本穿透直球</option>
                            <option value="tolerant_recheck">高容忍复核防误杀</option>
                            <option value="low_eta_first">低人噪优先 (省验证税)</option>
                            <option value="star_reward_first">名义高回报优先</option>
                            <option value="fence_sit_then_pick">骑墙后站队 (t_switch)</option>
                            <option value="direct_commit">跳过试探直接重注</option>
                          </select>
                        </div>
                        <div>
                          <span className="text-slate-400 block">锁定信念门槛 τ_high</span>
                          <input
                            type="number"
                            step="0.05"
                            value={pol.params?.tauHigh ?? 0.52}
                            onChange={(e) =>
                              mutate((d) => {
                                d.policyPool[pIdx].params = {
                                  ...d.policyPool[pIdx].params,
                                  tauHigh: parseFloat(e.target.value) || 0.5,
                                };
                              })
                            }
                            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono"
                          />
                        </div>
                        <div>
                          <span className="text-slate-400 block">放弃信念下限 τ_low</span>
                          <input
                            type="number"
                            step="0.05"
                            value={pol.params?.tauLow ?? 0.15}
                            onChange={(e) =>
                              mutate((d) => {
                                d.policyPool[pIdx].params = {
                                  ...d.policyPool[pIdx].params,
                                  tauLow: parseFloat(e.target.value) || 0.15,
                                };
                              })
                            }
                            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono"
                          />
                        </div>
                        <div>
                          <span className="text-slate-400 block">最大容忍非推进次数</span>
                          <input
                            type="number"
                            min={0}
                            max={10}
                            value={pol.params?.maxFailStreak ?? 0}
                            onChange={(e) =>
                              mutate((d) => {
                                d.policyPool[pIdx].params = {
                                  ...d.policyPool[pIdx].params,
                                  maxFailStreak: parseInt(e.target.value) || 0,
                                };
                              })
                            }
                            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono"
                          />
                        </div>
                        <div>
                          <span className="text-slate-400 block">探测动作选择</span>
                          <select
                            value={pol.params?.probeActionId || ''}
                            onChange={(e) =>
                              mutate((d) => {
                                d.policyPool[pIdx].params = {
                                  ...d.policyPool[pIdx].params,
                                  probeActionId: e.target.value,
                                };
                              })
                            }
                            className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                          >
                            {struct.actions
                              .filter((a) => a.kind === 'probe')
                              .map((a) => (
                                <option key={a.id} value={a.id}>
                                  {a.name}
                                </option>
                              ))}
                          </select>
                        </div>
                      </div>
                    )}

                    {/* Low-Code Rule Builder */}
                    {pol.sourceType === 'rule_chain' && (
                      <div className="space-y-1.5">
                        {(pol.rules || []).map((rule, rIdx) => (
                          <div key={rule.id} className="flex flex-wrap items-center gap-1.5 text-[11px]">
                            <span className="font-mono text-indigo-400">IF</span>
                            <select
                              value={rule.metric}
                              onChange={(e) =>
                                mutate((d) => {
                                  d.policyPool[pIdx].rules![rIdx].metric =
                                    e.target.value as RuleConditionRow['metric'];
                                })
                              }
                              className="bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5"
                            >
                              <option value="max_belief">目标信念 belief</option>
                              <option value="fail_streak">连续非推进次数</option>
                              <option value="step_t">当前轮次 t</option>
                              <option value="budget_rem">剩余预算 B_rem</option>
                            </select>
                            <select
                              value={rule.operator}
                              onChange={(e) =>
                                mutate((d) => {
                                  d.policyPool[pIdx].rules![rIdx].operator =
                                    e.target.value as RuleConditionRow['operator'];
                                })
                              }
                              className="bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5 font-mono"
                            >
                              <option value=">=">&gt;=</option>
                              <option value="<=">&lt;=</option>
                              <option value=">">&gt;</option>
                              <option value="<">&lt;</option>
                            </select>
                            <input
                              type="number"
                              step="0.05"
                              value={rule.threshold}
                              onChange={(e) =>
                                mutate((d) => {
                                  d.policyPool[pIdx].rules![rIdx].threshold =
                                    parseFloat(e.target.value) || 0;
                                })
                              }
                              className="w-16 bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5 font-mono"
                            />
                            <span className="font-mono text-emerald-400">THEN 对</span>
                            <select
                              value={rule.targetSelector}
                              onChange={(e) =>
                                mutate((d) => {
                                  d.policyPool[pIdx].rules![rIdx].targetSelector =
                                    e.target.value as RuleConditionRow['targetSelector'];
                                })
                              }
                              className="bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5"
                            >
                              <option value="highest_belief">期望信念最高对象</option>
                              <option value="lowest_eta">人噪 η 最低透明对象</option>
                              <option value="entity_0">实体 #1</option>
                              <option value="entity_1">实体 #2</option>
                            </select>
                            <span>执行</span>
                            <select
                              value={rule.actionId}
                              onChange={(e) =>
                                mutate((d) => {
                                  d.policyPool[pIdx].rules![rIdx].actionId = e.target.value;
                                })
                              }
                              className="bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5 text-amber-300"
                            >
                              {struct.actions.map((a) => (
                                <option key={a.id} value={a.id}>
                                  {a.name}
                                </option>
                              ))}
                            </select>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Custom JS Code Editor */}
                    {pol.sourceType === 'js_function' && (
                      <textarea
                        rows={8}
                        value={pol.jsCode || ''}
                        onChange={(e) =>
                          mutate((d) => {
                            d.policyPool[pIdx].jsCode = e.target.value;
                          })
                        }
                        spellCheck={false}
                        className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 font-mono text-[11px] text-emerald-300 focus:border-indigo-500 outline-none leading-relaxed"
                      />
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="px-5 py-3 border-t border-slate-800 bg-slate-950/90 flex flex-wrap items-center justify-between gap-2">
          <button
            onClick={() => {
              const copy = structuredClone(draft);
              copy.id = `custom_${Date.now().toString().slice(-4)}`;
              copy.name = `${copy.name} (自定义副本)`;
              onSaveAsNew(copy);
              onClose();
            }}
            className="px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5"
          >
            <CopyPlus className="w-3.5 h-3.5" /> 另存为新场景案例
          </button>

          <div className="flex gap-2">
            <button
              onClick={onClose}
              className="px-4 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-300"
            >
              取消
            </button>
            <button
              onClick={() => {
                onApply(draft);
                onClose();
              }}
              className="px-5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20"
            >
              应用结构并实时重绘相图
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
