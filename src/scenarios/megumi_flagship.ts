/**
 * Flagship Template: How to Win Over Your Ideal Megumi Kato (如何追到理想中的加藤惠)
 *
 * Exercises EVERY variable of the framework in one grounded, realistic, high-fun scenario:
 * - Heterogeneous 4-type Population Pool (True Megumi w/ strong false-negative flat affect,
 *   Normal Reliable w/ adjustable expectation utility U_normal, High-Flattery Fake-Positive,
 *   True Cold Uninterested looking identical to Megumi)
 * - Active Rival Competition (N=3 exclusive Polymatrix: Megumi is rarely uncontested in reality!)
 * - 3-Stage Energy-Field Softmax Channel (self expression beta_out, env clarity beta_base, receiver bias)
 * - 5-Action Generalized Space with Per-Layer Penetration (grand_confess vs sincere_private)
 * - Adjustable Expectation Knob (U_normal: 0 = Megumi-only purist -> 80 = relaxed expectation)
 */

import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, PolicyFn, ScenarioConfig } from '../core/types.js';
import { createNeutralObjective } from '../utilities/presets.js';

function didWinTarget(h: readonly FullHistoryRecord[], agentId: string): boolean {
  for (const r of h) {
    if (r.toId === 'target' && r.intendedActionIdx >= 3 && r.observedActionIdx >= 3) {
      return r.fromId === agentId;
    }
  }
  return false;
}

/** Rebinds player_A's utilityFn cleanly on a cloned ScenarioConfig (avoids closure staleness!) */
function bindPlayerAUtility(sc: ScenarioConfig, uNormal: number, lam: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._uNormal = uNormal;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._lambda = lam;
  sc.agents[0].objective.utilityFn = (h, f) => {
    const won = didWinTarget(h, f.id);
    const tState = f.peerTrueStates['target'];
    const reward = won ? (tState === 2 ? 30 + 70 : tState === 1 ? uNormal : 0) : 0;
    const ruined = h.some((r) => r.fromId === f.id && r.intendedActionIdx >= 3 && r.intendedActionIdx <= 4 && tState === 0);
    return reward + f.selfValueBonus - lam * ((ruined ? 15 : 0) + f.budgetSpent);
  };
}

export const MEGUMI_FLAGSHIP_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_flagship',
  shortLabel: '★ 旗舰：追加藤惠',
  name: '★ 旗舰模板：如何追到理想中的加藤惠（含情敌竞争 · 表达修炼 · 预期调整）',
  displayMode: 'focal_policy_phase',
  envRationale: 'T=6 轮模拟从初识到确立关系的完整窗口；引入活跃情敌 B（排他名额先到先得），打破“理想加藤惠没人追”的动漫童话假设。',
  sceneContext: '【情境】你在现实人群中寻找像“加藤惠”一样表面平淡如路人、内心却极其靠谱的理想伴侣，而且她身边大概率还有活跃的情敌在竞争。 【冲突】真·加藤惠表面极其冷淡（和真没兴趣的人几乎一模一样），客套海王反而热情十倍；你自身表达可能跑偏，预算也有限，拖太久还可能被情敌抢先。 【问题】当你提升自身表达（β_out）、稍微放宽目标预期（U_normal）或面临不同情敌强度时，该佛系撤退、快刀严筛、慢热私下破冰，还是高调抢跑？',
  coreConclusion: '（500次仿真实测）在默认半计成本（λ=0.5）与情敌竞争下：若死磕完美加藤惠（U_normal=0），因占比仅 15% 且存在情敌截胡，全线为必亏死区（W）；只有当你同时“放宽对普通靠谱对象的预期（U_normal ≥ 60）”并“提升自身表达清晰度（β_out ≥ 1.2~2.8）”时，右上角才会相变为慢热私下破冰（L）占优。若将成本敏感度调至 λ=0（不在乎过程花费、只看成功率），则全线翻转为 L 占优。',
  participants: {
    activePlayer: '你（player_A）：携带自身输出表达核 M_out（β_out 可调），在撤退（W）、快刀严筛（S）、慢热私下破冰（L）与高调抢跑（G）中择优。',
    opponents: '活跃情敌 B（rival_B，预算 B_rival 可调，先到先得排他竞争）+ 4 类不可知目标人群池（15% 真·加藤惠 / 25% 普通靠谱 / 25% 热情客套 / 35% 真·冷淡无感）。',
    collapsedDimensions: ['全系统变量几乎全开（异质池 + 三段核 + 分渠道穿透 + 排他情敌 + 预期效用旋钮），仅默认固定策略不动态演化。'],
  },
  applicableScope: '含排他情敌竞争、自身表达失真、假阴性路人女主与预期调整的全变量社交筛选模型。',
  assumptions: [
    { parameter: '自身表达清晰度 β_out（可调）', valueSummary: '0.4（直男乱表达）→ 3.6（清晰真诚）', realityMeaning: '不教具体话术，作为外生黑盒衡量你把真心准确传达出来的能力。' },
    { parameter: '普通靠谱对象预期认可度 U_normal（可调）', valueSummary: '0（非加藤惠不可）→ 80（放宽预期）', realityMeaning: '衡量你稍微调低理想预期后，与普通直率靠谱对象在一起能获得的幸福感。' },
    { parameter: '情敌竞争预算 B_rival（可调）', valueSummary: '0（无人追童话）→ 90（激烈抢跑）', realityMeaning: '现实中加藤惠大概率有人追；情敌预算越高，你慢热试探被截胡的风险越大。' },
    { parameter: '环境底噪清晰度 β_base（可调）', valueSummary: '0.4 → 3.6（默认 2.0）', realityMeaning: '双方所处社交场合的客观清晰度。' },
    { parameter: '自身总精力预算 B₀（可调）', valueSummary: '30 → 120（默认 80）', realityMeaning: '你愿意在一段关系筛选中投入的总时间与情绪预算。' },
  ],
  limitations: [
    '本模板将“真·加藤惠”与“普通靠谱对象”的收益静态编码，未模拟确立关系后长期磨合产生的动态增值。',
    '情敌 B 采用固定策略，未模拟情敌针对你的出招实时升级内卷。',
  ],
  meta: {
    id: 'megumi_flagship',
    name: '★ 旗舰模板：如何追到理想中的加藤惠',
    orthogonalAxis: '自身表达清晰度 β_out vs 目标预期宽容度 U_normal（可自由切换情敌预算/环境底噪/总预算）',
    refutedAttribution: {
      wrongAttribution: '把追不到归咎于“不够舔”或“话术不行”，忽视自身表达前级坍缩、预期门槛与情敌截胡的结构性约束',
      trapAction: '自身表达未理顺时盲目高调表白，或面对情敌竞争仍无止损死磕',
      phaseVariable: 'β_out、U_normal 与 B_rival',
    },
    blindSpots: ['未包含确立关系后的长期动态演化。'],
  },
  knobs: [
    {
      path: 'agents[0].outKernel.beta',
      label: '自身表达清晰度 β_out',
      min: 0.4, max: 3.6, step: 0.8, defaultValue: 2.0,
      sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6],
    },
    {
      path: 'expectation_U_normal',
      label: '普通靠谱预期认可度 U_normal',
      min: 0, max: 80, step: 20, defaultValue: 40,
      sweepValues: [0, 20, 40, 60, 80],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const lam = (sc as any)._lambda ?? 0.5;
        bindPlayerAUtility(sc, val, lam);
      },
    },
    {
      path: 'cost_weight_lambda',
      label: '成本敏感度 λ（0=只看成功率, 1=算净收益）',
      min: 0, max: 1, step: 0.25, defaultValue: 0.5,
      sweepValues: [0, 0.25, 0.5, 0.75, 1.0],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const uNormal = (sc as any)._uNormal ?? 40;
        bindPlayerAUtility(sc, uNormal, val);
      },
    },
    {
      path: 'agents[1].outKernel.beta',
      label: '情敌表达清晰度 β_rival',
      min: 0.4, max: 3.6, step: 0.8, defaultValue: 2.0,
      sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6],
    },
    {
      path: 'agents[1].budgetMax',
      label: '情敌竞争预算 B_rival',
      min: 0, max: 90, step: 30, defaultValue: 60,
      sweepValues: [0, 30, 60, 90],
    },
    {
      path: 'environment.baseKernel.beta',
      label: '环境底噪清晰度 β_base',
      min: 0.4, max: 3.6, step: 0.8, defaultValue: 2.0,
      sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6],
    },
    {
      path: 'agents[0].budgetMax.time',
      label: '自身时间预算 B_time',
      min: 10, max: 60, step: 10, defaultValue: 40,
      sweepValues: [10, 20, 30, 40, 50, 60],
    },
    {
      path: 'agents[0].budgetMax.money',
      label: '自身金钱预算 B_money',
      min: 10, max: 60, step: 10, defaultValue: 40,
      sweepValues: [10, 20, 30, 40, 50, 60],
    },
  ],
  defaultAxes: {
    xPath: 'agents[0].outKernel.beta',
    yPath: 'expectation_U_normal',
  },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, money: 0, emotion: 0 }, penetration: 0, isTerminal: true, bypassChannel: true, rationale: '零成本体面撤退，不入局或及时止损。' },
      { id: 'idle', index: 1, name: '日常路过', cost: { time: 1, money: 0, emotion: 0 }, penetration: 0, isTerminal: false, rationale: '极低时间成本观望；也是加藤惠与无感型最常发出的平淡信号。' },
      { id: 'probe', index: 2, name: '日常约饭试探', cost: { time: 4, money: 4, emotion: 2 }, penetration: { out: 0.5, base: 1.5, in: 1.0 }, isTerminal: false, rationale: '均衡消耗少量时间/金钱/情绪，自带温和破冰穿透力。' },
      { id: 'grand_confess', index: 3, name: '高调大场面表白', cost: { time: 2, money: 28, emotion: 18 }, penetration: { out: 0, base: 8, in: 0 }, isTerminal: true, rationale: '极省时间，但极度消耗金钱与面子情绪，能击穿环境噪声却穿透不了加藤惠防备。' },
      { id: 'sincere_private', index: 4, name: '私下用心破冰', cost: { time: 16, money: 6, emotion: 10 }, penetration: { out: 2.0, base: 1.5, in: 8.0 }, isTerminal: true, rationale: '省钱但极耗时间与情绪精力，专门穿透平淡外壳与个人防备。' },
      { id: 'self_improve', index: 5, name: '修炼表达（无鸡汤加分）', cost: { time: 14, money: 4, emotion: 4 }, penetration: 0, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 2.0 }, rationale: '不白送任何鸡汤分，唯一收益是提升 β_out (+2.0)，真实代价是消耗大量时间与机会窗口（可能被情敌抢先截胡！）。' },
    ];

    // Exclusive winner check: first agent to deliver idx>=3 to target wins exclusively
    const didWinTarget = (h: readonly FullHistoryRecord[], agentId: string) => {
      for (const r of h) {
        if (r.toId === 'target' && r.intendedActionIdx >= 3 && r.observedActionIdx >= 3) {
          return r.fromId === agentId;
        }
      }
      return false;
    };

    const scenario: ScenarioConfig & { _uNormal?: number; _lambda?: number } = {
      _uNormal: 40,
      _lambda: 0.5,
      meta: MEGUMI_FLAGSHIP_TEMPLATE.meta,
      horizonT: 6,
      environment: { baseKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0, 0, 0, 0, 0] } },
      agents: [
        {
          id: 'player_A', name: '你（主角）', priorState1: 0.5, fixedTrueState: 1,
          budgetMax: { time: 40, money: 40, emotion: 40 },
          rationale: '携带自身表达核 M_out（β_out 可调，且可通过 self_improve 动作在局内付费提升），并通过 λ 调节成本敏感度。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 1.5, 0, -0.5, -0.5, 0] },
          inKernel: { enabled: false },
          policyId: 'L',
          policyFn: () => ({ targetId: 'target', actionId: 'withdraw' }),
          objective: {
            description: 'U_A = (V_face[30] + V_gentle[70])·I(win ∧ s_T=2) + U_normal·I(win ∧ s_T=1) + V_self - λ·[ΣC(a_t) + 15·I(commit ∧ s_T=0)]',
            rationale: '颜值与温柔正交分布；普通靠谱女生收益 U_normal 可调至 0；V_self 记录局内修炼自身带来的长期价值积累；λ 控制是否计较过程花费。',
            successCondition: (h, f) => didWinTarget(h, f.id) && f.peerTrueStates['target'] >= 1,
            ruinCondition: (h, f) =>
              h.some((r) => r.fromId === f.id && r.intendedActionIdx >= 3 && r.intendedActionIdx <= 4 && f.peerTrueStates['target'] === 0),
            utilityFn: (h, f) => {
              const won = didWinTarget(h, f.id);
              const tState = f.peerTrueStates['target'];
              const uNormal = scenario._uNormal ?? 40;
              const lam = scenario._lambda ?? 0.5;
              const reward = won ? (tState === 2 ? 100 : tState === 1 ? uNormal : 0) : 0;
              const ruined = h.some((r) => r.fromId === f.id && r.intendedActionIdx >= 3 && r.intendedActionIdx <= 4 && tState === 0);
              return reward + f.selfValueBonus - lam * ((ruined ? 15 : 0) + f.budgetSpent);
            },
          },
        },
        {
          id: 'rival_B', name: '异质情敌池 B（3类人类竞争者）', priorState1: 0.5, fixedTrueState: 1, budgetMax: 60,
          rationale: '显性颜值不止加藤惠有，高颜值群体天然吸引三类不同人类情敌：高调直球型（40%）、慢热真诚劲敌（35%）、犹豫观望型（25%）。',
          policyDescription: '每局按比例抽样：海王快速大场面施压；真诚劲敌持续试探并私下破冰；犹豫者仅观望试探。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 1.0, 0, 0, 0, 0] },
          inKernel: { enabled: false },
          policyId: 'rival_pool',
          policyFn: (selfState) => ({ targetId: 'target', actionId: selfState.t === 0 ? 'probe' : 'idle' }),
          populationPool: [
            {
              weight: 0.40, label: '高调直球型（看重显性颜值、快节奏）',
              variant: {
                fixedTrueState: 1,
                policyDescription: '首轮试探，第 1 轮直接高调大场面表白，不愿慢热消耗。',
                policyFn: (selfState) => {
                  if (selfState.budgetRem < 24) return { targetId: 'target', actionId: 'withdraw' };
                  return { targetId: 'target', actionId: selfState.t >= 1 ? 'grand_confess' : 'probe' };
                },
              },
            },
            {
              weight: 0.35, label: '慢热真诚劲敌（同样懂私下破冰）',
              variant: {
                fixedTrueState: 1,
                policyDescription: '稳定约饭试探 2 轮，收到积极反馈或第 2 轮起转私下真诚破冰。',
                policyFn: (selfState, history) => {
                  if (selfState.budgetRem < 24) return { targetId: 'target', actionId: 'withdraw' };
                  const pos = history.filter((h) => h.direction === 'incoming' && h.peerId === 'target' && (h.observedOpponentActionIdx ?? 0) >= 2).length;
                  if (pos >= 1 || selfState.t >= 2) return { targetId: 'target', actionId: 'sincere_private' };
                  return { targetId: 'target', actionId: 'probe' };
                },
              },
            },
            {
              weight: 0.25, label: '犹豫观望型（低威胁路人暗恋者）',
              variant: {
                fixedTrueState: 1,
                policyDescription: '仅低成本观望与偶尔约饭，不敢发起实质破冰。',
                policyFn: (selfState) => ({ targetId: 'target', actionId: selfState.t % 2 === 0 ? 'probe' : 'idle' }),
              },
            },
          ],
          objective: {
            description: 'U_B = 100·I(win ∧ s_T≥1) - 20·I(commit ∧ s_T=0) - ΣC(a_t)',
            rationale: '情敌追求抢先独占目标（s≥1），同样承受表白失败的声誉/情绪损失(-20)与行动预算消耗，避免情敌成为无限资源的作弊对手。',
            successCondition: (h, f) => didWinTarget(h, f.id) && f.peerTrueStates['target'] >= 1,
            ruinCondition: (h, f) =>
              h.some((r) => r.fromId === f.id && r.intendedActionIdx >= 3 && f.peerTrueStates['target'] === 0),
            utilityFn: (h, f) => {
              const won = didWinTarget(h, f.id);
              const tState = f.peerTrueStates['target'];
              const ruined = h.some((r) => r.fromId === f.id && r.intendedActionIdx >= 3 && tState === 0);
              return (won && tState >= 1 ? 100 : 0) - (ruined ? 20 : 0) - f.budgetSpent;
            },
          },
        },
        {
          id: 'target', name: '四类异质目标池', priorState1: 0.4, budgetMax: 100,
          rationale: '15% 真·加藤惠（显性颜值30 + 隐性温柔70，多维筛选追求者）、25% 普通靠谱、25% 热情客套、35% 真·冷淡无感。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'target_pool',
          policyFn: (selfState, history) => {
            const suitors = ['player_A', 'rival_B'];
            // Megumi (s=2) multi-dimensional screening across suitors:
            // Penalizes grand_confess pressure, scores stability (probe count) + sincerity, responds to best non-pressuring suitor
            if (selfState.selfTrueState === 2) {
              const scores = suitors.map((sid) => {
                const inc = history.filter((h) => h.direction === 'incoming' && h.peerId === sid);
                const pressured = inc.some((h) => h.observedOpponentActionId === 'grand_confess');
                const probes = inc.filter((h) => h.observedOpponentActionId === 'probe').length;
                const sincere = inc.some((h) => h.observedOpponentActionId === 'sincere_private');
                return { sid, score: pressured ? -10 : probes + (sincere ? 3 : 0) };
              });
              const topScore = Math.max(...scores.map((s) => s.score));
              return scores.map(({ sid, score }) => ({
                targetId: sid,
                actionId: score > 0 && score === topScore ? 'probe' : 'idle',
              }));
            }
            return suitors.map((sid) => ({
              targetId: sid,
              actionId: selfState.selfTrueState === 1 ? 'probe' : 'idle',
            }));
          },
          objective: createNeutralObjective(),
          populationPool: [
            {
              weight: 0.15, label: '高颜值 + 隐性温柔（真·加藤惠, s=2）',
              variant: {
                fixedTrueState: 2,
                outKernel: { enabled: true, beta: 0.8, gamma: 0, h: [0, 2.5, -1.0, -2.0, -2.0, -2.0] },
                inKernel: { enabled: false },
                objective: {
                  description: 'U_M = 100·I(sincere_private) + 15·N(probe) - 30·I(grand_confess) - ΣC(a_t)',
                  rationale: '加藤惠看重稳定低摩擦的日常相处(+15/轮)与真诚私下破冰(+100)，但对浮夸大场面表白产生社交尴尬与心理压迫(-30)，因此主动筛选追求者。',
                  successCondition: (h) => h.some((r) => r.toId === 'target' && r.observedActionId === 'sincere_private'),
                  utilityFn: (h, f) => {
                    const gotSincere = h.some((r) => r.toId === 'target' && r.observedActionId === 'sincere_private');
                    const nProbes = h.filter((r) => r.toId === 'target' && r.observedActionId === 'probe').length;
                    const gotGrand = h.some((r) => r.toId === 'target' && r.observedActionId === 'grand_confess');
                    return (gotSincere ? 100 : 0) + 15 * nProbes - (gotGrand ? 30 : 0) - f.budgetSpent;
                  },
                },
              },
            },
            {
              weight: 0.25, label: '普通颜值 + 隐性温柔靠谱 (s=1)',
              variant: {
                fixedTrueState: 1,
                outKernel: { enabled: false },
                inKernel: { enabled: false },
                objective: {
                  description: 'U_N = 80·I(observed_idx ≥ 3) - ΣC(a_t)',
                  rationale: '普通直率靠谱女生对公开表白与私下表白无额外排斥，只要对方付出明确实质承诺(idx≥3)即可获得正向关系收益(+80)。',
                  successCondition: (h) => h.some((r) => r.toId === 'target' && r.observedActionIdx >= 3),
                  utilityFn: (h, f) => (h.some((r) => r.toId === 'target' && r.observedActionIdx >= 3) ? 80 : 0) - f.budgetSpent,
                },
              },
            },
            {
              weight: 0.25, label: '高颜值 + 热情客套陷阱 (s=0)',
              variant: { fixedTrueState: 0, outKernel: { enabled: true, beta: 1.0, gamma: 0, h: [0, -1.0, 2.5, 0, 0, -2.0] } },
            },
            {
              weight: 0.35, label: '普通颜值 + 真·冷淡无感 (s=0)',
              variant: { fixedTrueState: 0, outKernel: { enabled: false }, inKernel: { enabled: false } },
            },
          ],
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '佛系撤退 (W)', policyFn: () => ({ targetId: 'target', actionId: 'withdraw' }) },
        {
          id: 'S', shortCode: 'S', name: '快刀严筛 (S)',
          policyFn: (selfState, history) => {
            const inc = history.filter((h) => h.direction === 'incoming' && h.peerId === 'target');
            const pos = inc.filter((h) => (h.observedOpponentActionIdx ?? 0) >= 2).length;
            const neg = inc.filter((h) => (h.observedOpponentActionIdx ?? 0) <= 1).length;
            if (pos >= 2) return { targetId: 'target', actionId: 'sincere_private' };
            if (neg >= 2 || selfState.t >= 3) return { targetId: 'target', actionId: 'withdraw' };
            return { targetId: 'target', actionId: 'probe' };
          },
        },
        {
          id: 'L', shortCode: 'L', name: '慢热私下破冰 (L)',
          policyFn: (selfState, history) => {
            const inc = history.filter((h) => h.direction === 'incoming' && h.peerId === 'target');
            const pos = inc.filter((h) => (h.observedOpponentActionIdx ?? 0) >= 2).length;
            if (pos >= 1 || selfState.t >= 1) return { targetId: 'target', actionId: 'sincere_private' };
            return { targetId: 'target', actionId: 'probe' };
          },
        },
        {
          id: 'T', shortCode: 'T', name: '先修炼2轮再破冰 (T)',
          policyFn: (selfState) => {
            if (selfState.t <= 1) return { targetId: 'target', actionId: 'self_improve' };
            if (selfState.t === 2) return { targetId: 'target', actionId: 'sincere_private' };
            return { targetId: 'target', actionId: 'withdraw' };
          },
        },
        {
          id: 'G', shortCode: 'G', name: '高调抢跑 (G)',
          policyFn: () => ({ targetId: 'target', actionId: 'grand_confess' }),
        },
      ],
    };

    return scenario;
  },
};
