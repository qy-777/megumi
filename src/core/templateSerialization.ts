/**
 * Serializable JSON Template Format & Runtime Hydrator
 * Enables creating, editing, saving (localStorage), importing (.json), and exporting (.json)
 * custom ScenarioTemplates directly in the local UI without losing function bindings.
 */

import { ScenarioTemplate, TemplateDisplayMode } from './template';
import { ActionSpec, FullHistoryRecord, KernelConfig, PolicyFn, ScenarioConfig, VisibilityLevel } from './types';
import {
  createDirectCommitPolicy,
  createDummyPassivePolicy,
  createImmediateWithdrawPolicy,
} from '../policies/presets';
import { createNeutralObjective } from '../utilities/presets';

export interface SerializableAgentSpec {
  id: string;
  name: string;
  priorState1: number;
  budgetMax: number;
  visibility?: VisibilityLevel;
  outKernel: KernelConfig;
  inKernel: KernelConfig;
  assumedKernel?: KernelConfig;
  policyPreset: 'withdraw' | 'probe_1' | 'probe_2' | 'direct_commit' | 'passive_peer';
  winReward: number;
  ruinPenalty: number;
  rationale?: string;
}

export interface SerializableTemplateJSON {
  id: string;
  shortLabel: string;
  name: string;
  displayMode?: TemplateDisplayMode;
  sceneContext: string;
  coreConclusion: string;
  applicableScope: string;
  horizonT: number;
  baseKernel: KernelConfig;
  actionSpace: ActionSpec[];
  agents: SerializableAgentSpec[];
  knobs: Array<{
    path: string | string[];
    label: string;
    min: number;
    max: number;
    step: number;
    defaultValue: number;
    sweepValues?: number[];
  }>;
  defaultAxes: { xPath: string; yPath: string };
}

function buildPolicyByPreset(preset: SerializableAgentSpec['policyPreset']): PolicyFn {
  switch (preset) {
    case 'withdraw':
      return createImmediateWithdrawPolicy();
    case 'direct_commit':
      return createDirectCommitPolicy('commit');
    case 'passive_peer':
      return createDummyPassivePolicy('probe', 'idle');
    case 'probe_1':
      return (selfState, history, context) => {
        const targetId = context.peerIds[0];
        const pos = history.filter((h) => h.direction === 'incoming' && h.peerId === targetId && (h.observedOpponentActionIdx ?? 0) >= 2).length;
        if (pos >= 1) return { targetId, actionId: 'commit' };
        if (selfState.t >= 2) return { targetId, actionId: 'withdraw' };
        return { targetId, actionId: 'probe' };
      };
    case 'probe_2':
    default:
      return (selfState, history, context) => {
        const targetId = context.peerIds[0];
        const pos = history.filter((h) => h.direction === 'incoming' && h.peerId === targetId && (h.observedOpponentActionIdx ?? 0) >= 2).length;
        if (pos >= 2) return { targetId, actionId: 'commit' };
        if (selfState.t >= 3) return { targetId, actionId: 'withdraw' };
        return { targetId, actionId: 'probe' };
      };
  }
}

/** Extract a clean editable JSON snapshot from any running ScenarioTemplate */
export function templateToEditableJSON(tmpl: ScenarioTemplate): SerializableTemplateJSON {
  const sc = tmpl.buildScenario();
  return {
    id: tmpl.id,
    shortLabel: tmpl.shortLabel,
    name: tmpl.name,
    displayMode: tmpl.displayMode ?? 'focal_policy_phase',
    sceneContext: tmpl.sceneContext,
    coreConclusion: tmpl.coreConclusion,
    applicableScope: tmpl.applicableScope,
    horizonT: sc.horizonT,
    baseKernel: { ...sc.environment.baseKernel },
    actionSpace: sc.agents[0].actionSpace.map((a) => ({ ...a })),
    agents: sc.agents.map((ag, idx) => ({
      id: ag.id,
      name: ag.name,
      priorState1: ag.priorState1,
      budgetMax: ag.budgetMax,
      visibility: ag.visibility ?? 'standard',
      outKernel: { ...ag.outKernel },
      inKernel: { ...ag.inKernel },
      assumedKernel: ag.assumedKernel ? { ...ag.assumedKernel } : undefined,
      policyPreset: idx === 0 ? 'probe_2' : 'passive_peer',
      winReward: idx === 0 ? 100 : 0,
      ruinPenalty: 0,
      rationale: ag.rationale,
    })),
    knobs: tmpl.knobs.map((k) => ({
      path: k.path,
      label: k.label,
      min: k.min,
      max: k.max,
      step: k.step,
      defaultValue: k.defaultValue,
      sweepValues: k.sweepValues ? [...k.sweepValues] : undefined,
    })),
    defaultAxes: { ...tmpl.defaultAxes },
  };
}

/** Create a brand-new starter template JSON */
export function createBlankTemplateJSON(): SerializableTemplateJSON {
  const uid = `custom_${Date.now().toString().slice(-4)}`;
  return {
    id: uid,
    shortLabel: `自定义 ${uid.slice(-4)}`,
    name: '自定义博弈模板（可自由编辑参数）',
    displayMode: 'focal_policy_phase',
    sceneContext: '【情境】请在此填写你的现实博弈场合。 【冲突】请填写核心两难冲突。 【问题】请填写你希望用相图回答的决策问题。',
    coreConclusion: '请先运行 2D 相变扫频，再根据实际相图结果填写结论。',
    applicableScope: '自定义场景范围。',
    horizonT: 5,
    baseKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 0, 0, 0] },
    actionSpace: [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'probe', index: 2, name: '试探', cost: 6, penetration: 0, isTerminal: false },
      { id: 'commit', index: 3, name: '重注穿透', cost: 30, penetration: 6, isTerminal: true },
    ],
    agents: [
      {
        id: 'focal', name: '决策主体 A', priorState1: 0.5, budgetMax: 100, visibility: 'standard',
        outKernel: { enabled: false }, inKernel: { enabled: false },
        policyPreset: 'probe_2', winReward: 100, ruinPenalty: 20,
      },
      {
        id: 'peer', name: '交互对手 B', priorState1: 0.45, budgetMax: 100, visibility: 'standard',
        outKernel: { enabled: false }, inKernel: { enabled: false },
        policyPreset: 'passive_peer', winReward: 0, ruinPenalty: 0,
      },
    ],
    knobs: [
      { path: 'environment.baseKernel.beta', label: '环境清晰度 β_base', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0, 0.8, 1.6, 2.4, 3.2, 4.0] },
      { path: 'agents[0].actionSpace[3].cost', label: '重注成本 C(commit)', min: 10, max: 60, step: 10, defaultValue: 30, sweepValues: [10, 20, 30, 40, 50, 60] },
    ],
    defaultAxes: { xPath: 'environment.baseKernel.beta', yPath: 'agents[0].actionSpace[3].cost' },
  };
}

/** Hydrate a SerializableTemplateJSON into a fully executable ScenarioTemplate */
export function hydrateJSONToTemplate(data: SerializableTemplateJSON): ScenarioTemplate {
  const meta = {
    id: data.id,
    name: data.name,
    orthogonalAxis: `${data.defaultAxes.xPath} vs ${data.defaultAxes.yPath}`,
    refutedAttribution: {
      wrongAttribution: '自定义模板（可在编辑面板中补充常见误区）',
      trapAction: '自定义陷阱动作',
      phaseVariable: data.defaultAxes.xPath,
    },
    blindSpots: ['自定义模板，请结合实际参数范围解读结论。'],
  };

  return {
    id: data.id,
    shortLabel: data.shortLabel,
    name: data.name,
    displayMode: data.displayMode ?? 'focal_policy_phase',
    sceneContext: data.sceneContext,
    coreConclusion: data.coreConclusion,
    applicableScope: data.applicableScope,
    participants: {
      activePlayer: data.agents[0]?.name ?? '主体 A',
      opponents: data.agents.slice(1).map((a) => a.name).join('、') || '无',
      collapsedDimensions: ['由自定义 JSON 模板配置决定。'],
    },
    assumptions: data.knobs.map((k) => ({
      parameter: k.label,
      valueSummary: `${k.min} → ${k.max}（默认 ${k.defaultValue}）`,
      realityMeaning: `点路径：${Array.isArray(k.path) ? k.path.join(', ') : k.path}`,
    })),
    limitations: ['本模板为用户自定义配置，结论仅在当前参数设定下有效。'],
    meta,
    knobs: data.knobs,
    defaultAxes: data.defaultAxes,
    buildScenario: (): ScenarioConfig => ({
      meta,
      horizonT: data.horizonT,
      environment: { baseKernel: { ...data.baseKernel } },
      agents: data.agents.map((ag, idx) => {
        const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
          h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
        const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
          h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);
        return {
          id: ag.id,
          name: ag.name,
          priorState1: ag.priorState1,
          fixedTrueState: idx === 0 ? 1 : undefined,
          budgetMax: ag.budgetMax,
          visibility: ag.visibility ?? 'standard',
          actionSpace: data.actionSpace.map((a) => ({ ...a })),
          outKernel: { ...ag.outKernel },
          inKernel: { ...ag.inKernel },
          assumedKernel: ag.assumedKernel ? { ...ag.assumedKernel } : undefined,
          policyId: ag.policyPreset,
          policyFn: buildPolicyByPreset(ag.policyPreset),
          rationale: ag.rationale,
          objective:
            ag.winReward > 0
              ? {
                  description: `成功 commit 得 +${ag.winReward}，误投扣 -${ag.ruinPenalty}，减累计成本。`,
                  successCondition: successFn,
                  ruinCondition: ruinFn,
                  utilityFn: (h, f) =>
                    (successFn(h, f) ? ag.winReward : 0) -
                    (ruinFn(h, f) ? ag.ruinPenalty : 0) -
                    f.budgetSpent,
                }
              : createNeutralObjective(),
        };
      }),
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: buildPolicyByPreset('withdraw') },
        { id: 'L', shortCode: 'L', name: '1次试探 (L)', policyFn: buildPolicyByPreset('probe_1') },
        { id: 'S', shortCode: 'S', name: '2次试探 (S)', policyFn: buildPolicyByPreset('probe_2') },
        { id: 'D', shortCode: 'D', name: '直接重注 (D)', policyFn: buildPolicyByPreset('direct_commit') },
      ],
    }),
  };
}
