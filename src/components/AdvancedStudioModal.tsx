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
  Sparkles,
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
      const idx = d.templateStructure.entities.length + 2;
      const newEnt: EntityDef = {
        id: `ent_${Date.now().toString().slice(-4)}`,
        name: `对称实体 #${idx}`,
        priorP0: 0.30,
        etaHuman: 0.0,
        budgetB: d.templateStructure.budgetMax,
        rewardU: 90,
        falseCommitLoss: 0,
        boundPolicyId: 'DummyPassivePolicy',
      };
      d.templateStructure.entities.push(newEnt);
    });
  };

  const addAction = (highSkillPreset: boolean = false) => {
    mutate((d) => {
      const newAct: DiscreteActionDef = highSkillPreset
        ? {
            id: `a_skill_${Date.now().toString().slice(-3)}`,
            name: '高技巧精准提问 (低成本高穿透 C=3, δ=0.38)',
            kind: 'probe',
            cost: 3,
            deltaPenetration: 0.38,
          }
        : {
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
    const defaultCode = `// 公理 3 标准签名: (state, context) => ({ targetId, actionId })
// state.history: 完整局部交互历史 [{ t, fromId, toId, actionId, costPaid, obsBucket }] (可跳过朴素贝叶斯!)
// state.beliefs[i]: 可选辅助朴素贝叶斯后验, state.budgetRem: 剩余预算 B_t^(i)
// context.entities[i].eta: 独立人噪 η_j, context.actions: 可用动作集 (含独立 C 与 δ)
let bestIdx = -1;
let bestScore = -1;
for (let i = 0; i < context.entities.length; i++) {
  const ent = context.entities[i];
  if (ent.id === state.selfId || state.lockedIds.includes(ent.id)) continue;
  // 示例：直接读取完整交互历史 state.history 回溯该实体的真实历史正反馈率
  const myEvents = state.history.filter(e => e.toId === ent.id && e.obsBucket !== null);
  const rawPosHits = myEvents.filter(e => e.obsBucket === 0).length;
  const rawNegHits = myEvents.filter(e => e.obsBucket === 2).length;
  if (rawNegHits >= 1) continue; // 历史出现明确拒绝即淘汰
  const score = (state.beliefs[i] + 0.12 * rawPosHits) * ent.rewardU - 20 * Math.max(0, ent.eta);
  if (score > bestScore) {
    bestScore = score;
    bestIdx = i;
  }
}
if (bestIdx < 0) return { targetId: '', actionId: 'STOP' };
const target = context.entities[bestIdx];
if (state.beliefs[bestIdx] >= 0.54) {
  return { targetId: target.id, actionId: '${commitId}' };
}
if (state.t === context.T) return { targetId: '', actionId: 'STOP' };
return { targetId: target.id, actionId: '${probeId}' };`;

    mutate((d) => {
      const newPol: PolicyDefinition = {
        id: `pol_js_${Date.now().toString().slice(-4)}`,
        name: `历史回溯JS函数策略 #${d.policyPool.length + 1}`,
        shortLabel: `历史JS#${d.policyPool.length + 1}`,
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
        selfId: 'focal_0',
        t: 1,
        budgetRem: struct.budgetMax,
        history: [],
        beliefs: struct.entities.map((e) => e.priorP0),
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
        selfEta: struct.focalSelfEta ?? 0,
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
      `编译通过！t=1 (空历史 history=[]) 试运行输出 => { targetId: "${dummyOut.targetId}", actionId: "${dummyOut.actionId}" }`
    );
  };

  const spilloverEnabled = Boolean(struct.optionalExtensions?.spilloverZ?.enabled);

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-6">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-5xl w-full max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
        {/* Top Modal Header */}
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between bg-slate-950/80">
          <div>
            <h2 className="text-base font-bold text-white">
              对称多实体交互建模工作台 & 策略工厂 (Peer Agents & Policy Studio)
            </h2>
            <p className="text-xs text-slate-400">
              严守 4 大正交原子构件：对称实体 (s_i, η_i, B_i) · 穿透解耦信道 (ε_base, D, C(a), δ(a)) · 自由策略函数 · 统一目标 (λ, α)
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
              ['entities', '1. 对称实体与自由拓扑 (Peer Agents)', Users],
              ['actions', '2. 动作集 A_i (成本 C 与穿透 δ 解耦)', Zap],
              ['distortion', '3. 非对称失真矩阵 D', Grid],
              ['utility', '4. 预算/风控与可选扩展挂载', ShieldCheck],
              ['policy_studio', '5. 策略工厂 (含完整历史 H_t)', Code2],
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
          {/* PANEL 1: SYMMETRIC PEER ENTITIES */}
          {tab === 'entities' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-sm font-semibold text-white">
                    公理 1：对称交互实体列表 (Peer Agents, 自由拓扑无锁死)
                  </span>
                  <p className="text-[11px] text-slate-400">
                    每个实体独立拥有 (s_i, η_i, B_i) 并可对称绑定任意主动策略（或绑定 DummyPassivePolicy 退化为单边受测对象）
                  </p>
                </div>
                <button
                  onClick={addEntity}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> 新增对称实体
                </button>
              </div>

              {/* Focal Agent #1 selfEta & Budget */}
              <div className="p-3 rounded-lg bg-indigo-950/30 border border-indigo-500/30 grid grid-cols-2 sm:grid-cols-4 gap-3 items-center">
                <div className="col-span-2">
                  <span className="text-indigo-300 font-semibold block">
                    焦点观测实体 #1 (当前评估视角)
                  </span>
                  <span className="text-[11px] text-slate-400">
                    其策略遍历下方策略池同台比较，信道叠加其自身人噪 η₁ + 对方人噪 η_j
                  </span>
                </div>
                <div>
                  <label className="text-[10px] text-slate-400 block">自身人噪 η₁ (-降/+增)</label>
                  <input
                    type="number"
                    step="0.05"
                    min={-0.8}
                    max={0.8}
                    value={struct.focalSelfEta ?? 0}
                    onChange={(e) =>
                      mutate((d) => {
                        d.templateStructure.focalSelfEta = parseFloat(e.target.value) || 0;
                      })
                    }
                    className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-amber-300"
                  />
                </div>
                <div>
                  <label className="text-[10px] text-slate-400 block">自身预算上限 B₁</label>
                  <input
                    type="number"
                    min={1}
                    value={struct.budgetMax}
                    onChange={(e) =>
                      mutate((d) => {
                        d.templateStructure.budgetMax = Math.max(1, parseFloat(e.target.value) || 30);
                      })
                    }
                    className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-white"
                  />
                </div>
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
                      <label className="text-[10px] text-slate-400 block">先验 P₀(s_i=1)</label>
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
                      <label className="text-[10px] text-slate-400 block">独立人噪 η_i</label>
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
                      <label className="text-[10px] text-slate-400 block">成功基准价值 U</label>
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
                      <label className="text-[10px] text-slate-400 block">对称绑定策略 π_i</label>
                      <select
                        value={ent.boundPolicyId || 'DummyPassivePolicy'}
                        onChange={(e) =>
                          mutate((d) => {
                            d.templateStructure.entities[idx].boundPolicyId = e.target.value;
                          })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1 text-indigo-300"
                      >
                        <option value="DummyPassivePolicy">DummyPassive (被动响应)</option>
                        {draft.policyPool.map((p) => (
                          <option key={p.id} value={p.id}>
                            主动: {p.shortLabel}
                          </option>
                        ))}
                      </select>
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

          {/* PANEL 2: DECOUPLED C(a) AND DELTA(a) */}
          {tab === 'actions' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-sm font-semibold text-white">
                    公理 2：离散动作集 A_i（成本 C(a) 与穿透力 δ(a) 独立解耦）
                  </span>
                  <p className="text-[11px] text-slate-400">
                    ε_eff(i→j, a) = clip(ε_base + η_i + η_j - δ(a), ε_min, ε_max)。允许定义“低成本、高穿透”的特定高技巧动作！
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => addAction(true)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600/20 border border-emerald-500/40 hover:bg-emerald-600/30 text-emerald-300 flex items-center gap-1"
                  >
                    <Sparkles className="w-3.5 h-3.5" /> + 低成本高穿透技巧动作
                  </button>
                  <button
                    onClick={() => addAction(false)}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> + 常规动作
                  </button>
                </div>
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
                        <option value="probe">probe (信号探测)</option>
                        <option value="commit">commit (重仓锁定)</option>
                        <option value="stop">stop (终止 STOP)</option>
                      </select>
                    </div>
                    <div className="col-span-2">
                      <label className="text-[10px] text-slate-400 block">
                        独立客观成本 C(a)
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
                        <label className="text-[10px] text-slate-400 block">
                          独立穿透力 δ(a)
                        </label>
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
                  3×3 非对称失真矩阵 D (行自动归一化)
                </h3>
                <p className="text-[11px] text-slate-400">
                  M_eff(i→j, a) = (1 - ε_eff)I + ε_eff D。行 0 为隐状态 s₁ 失真分布；行 2 为隐状态 s₀ 失真分布。
                </p>
              </div>

              <div className="bg-slate-950/80 p-4 rounded-xl border border-slate-800 max-w-xl">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="py-2 text-left">基准信号 \ 失真后观测信号 â</th>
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
                                value={Number(
                                  (struct.distortionD[rIdx]?.[cIdx] ?? 0.33).toFixed(2)
                                )}
                                onChange={(e) => {
                                  const v = Math.max(0, parseFloat(e.target.value) || 0);
                                  mutate((d) => {
                                    const row = [
                                      ...(d.templateStructure.distortionD[rIdx] || [0.2, 0.6, 0.2]),
                                    ];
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

          {/* PANEL 4: CORE BUDGET/RUIN & STRICTLY ISOLATED OPTIONAL EXTENSIONS */}
          {tab === 'utility' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="bg-slate-950/70 p-4 rounded-xl border border-slate-800 space-y-3">
                <h3 className="text-sm font-semibold text-white">核心层参数 (公理 1～4)</h3>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-slate-400 block mb-1">最大轮次 T</label>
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
                    <label className="text-slate-400 block mb-1">环境固有底噪 ε_base</label>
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
                    <label className="text-slate-400 block mb-1">成功名额上限</label>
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
                  <div>
                    <label className="text-slate-400 block mb-1">净亏损翻车阈值 (Ruin)</label>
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
                </div>
                <label className="flex items-center gap-2 text-slate-200 cursor-pointer pt-1">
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
                  <span>对隐状态 s₀ 错误执行重仓锁定直接计为翻车事件 (Ruin)</span>
                </label>
              </div>

              {/* Isolated Optional Extensions Box */}
              <div className="bg-slate-950/50 p-4 rounded-xl border border-dashed border-slate-700 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-300">
                    可选应用扩展包 (特例剥离，非核心公理)
                  </h3>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-400">
                    Optional Extension
                  </span>
                </div>
                <p className="text-[11px] text-slate-400">
                  全局公开状态 z_t 或跨组切换溢出惩罚严格剥离在核心层之外，仅在此开关显式挂载时对特定模板生效：
                </p>
                <label className="flex items-center gap-2 text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={spilloverEnabled}
                    onChange={(e) =>
                      mutate((d) => {
                        if (!d.templateStructure.optionalExtensions) {
                          d.templateStructure.optionalExtensions = {};
                        }
                        d.templateStructure.optionalExtensions.spilloverZ = {
                          enabled: e.target.checked,
                          factionSwitchPenalty:
                            d.templateStructure.optionalExtensions.spilloverZ
                              ?.factionSwitchPenalty ?? 15,
                        };
                      })
                    }
                    className="accent-amber-500"
                  />
                  <span>挂载跨组公开状态溢出插件 (spilloverZ)</span>
                </label>
                {spilloverEnabled && (
                  <div>
                    <label className="text-slate-400 block mb-1">跨组摇摆溢出惩罚值</label>
                    <input
                      type="number"
                      value={
                        struct.optionalExtensions?.spilloverZ?.factionSwitchPenalty ?? 15
                      }
                      onChange={(e) =>
                        mutate((d) => {
                          if (d.templateStructure.optionalExtensions?.spilloverZ) {
                            d.templateStructure.optionalExtensions.spilloverZ.factionSwitchPenalty =
                              parseFloat(e.target.value) || 0;
                          }
                        })
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 font-mono text-amber-300"
                    />
                  </div>
                )}
              </div>
            </div>
          )}

          {/* PANEL 5: POLICY STUDIO */}
          {tab === 'policy_studio' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    公理 3：自由静态策略工厂 (完整历史 H_t^(i) 完全开放)
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    <code className="text-indigo-300">state.history</code> 提供完整局部交互序列；朴素贝叶斯 <code className="text-indigo-300">state.beliefs</code> 仅作可选压缩统计量
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={addRulePolicy}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-indigo-500/30 flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> 新增规则链策略
                  </button>
                  <button
                    onClick={addJsPolicy}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                  >
                    <Code2 className="w-3.5 h-3.5" /> 新增完整历史 JS 函数策略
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
                            <option value="high_cost_penetrate">高穿透动作优先</option>
                            <option value="tolerant_recheck">高容忍复核防误杀</option>
                            <option value="low_eta_first">低人噪优先 (省验证税)</option>
                            <option value="star_reward_first">名义高回报优先</option>
                            <option value="fence_sit_then_pick">观望后择优锁定</option>
                            <option value="direct_commit">跳过试探直接重注</option>
                          </select>
                        </div>
                        <div>
                          <span className="text-slate-400 block">锁定门槛 τ_high</span>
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
                          <span className="text-slate-400 block">放弃下限 τ_low</span>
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
                          <span className="text-slate-400 block">容忍非推进次数</span>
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
                          <span className="text-slate-400 block">选用探测动作</span>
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

                    {pol.sourceType === 'rule_chain' && (
                      <div className="space-y-1.5">
                        {(pol.rules || []).map((rule, rIdx) => (
                          <div
                            key={rule.id}
                            className="flex flex-wrap items-center gap-1.5 text-[11px]"
                          >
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
                              <option value="max_belief">辅助信念 belief</option>
                              <option value="fail_streak">连续非推进次数</option>
                              <option value="history_len">历史事件长度 |H_t|</option>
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
                              <option value="highest_belief">期望信念最高实体</option>
                              <option value="lowest_eta">人噪 η 最低透明实体</option>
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

                    {pol.sourceType === 'js_function' && (
                      <textarea
                        rows={10}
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
