# WorldKit 2.0.0rc16 · 全席位可选效用与策略

替换 wheel、browser-sdk.zip 和 manifest.json，核对 SHA256SUMS。沿用 rc15 的原生物理、PlayerView 与回放 Schema。WorldKit 的作者字段用 validate 和 compile_world 验证。关系协议见 RC15_MIGRATION.md。已发布世界的 8 个参考指纹见 RC14_MIGRATION.md。

## 每个 people[i] 都可设置

下面是合并到一席的片段。假设行动 12 是该席可向 7 发起的定向 task，单次消耗 1 点 energy。本人预期 score 增加 2，扣除成本后的预估效用增量为 3。成功与否仍由世界规则决定。

```json
{
  "strategy": "utility",
  "utility": [
    {"kind":"score","weight":2},
    {"kind":"energy","weight":1}
  ],
  "forecasts": [
    {"kind":"task","action":12,"peer":7,
     "changes":[{"kind":"score","delta":2}]}
  ]
}
```

- 世界账本由真实执行、结算与预算规则写入。作者考核继续用 objectives(view.info.visible, name)，可返回 True、False 或 None。展示结局由产品处理。utility 是本席对已知结果的线性评价，forecasts 是本席对行动带来变化的声明式预测，均不改物理账、门禁、玩家菜单或考核。
- strategy 为 rules 时只用本席规则，未命中就 idle。无需 utility 或 forecasts。strategy 为 utility 时仅比较本席声明的预测，可保留不启用的 rules，要求有非空 utility 和 forecasts。两种显式策略可省 mode。未设置 strategy 沿用 rc14/rc15 行为，包括既有 strict、mode 与菜单平局顺序。仅配置 utility 可独立展示，不会开启最大化。
- 显式 rules 的同一规则若有多个等价合法选项，按语义键稳定排序后用该规则权重区间内剩余随机坐标选择。显式 utility 的等价最高正估值用当步策略随机坐标选择。选择不依赖当前控制者或名单首位。旧数据未开启这些策略时维持原结果。
- 控制者由宿主在 policies_for 返回后替换 HumanSeat 或 ExternalSeat。自动试演和代打须保留相应 Local，或在已结算边界 w.restore(checkpoint,seats=...) 换回 Local。将路径补 idle 代表明确等待，不能调用代打。传 delegated 只标记人类输入的来源，不会启动自动决策。每局重新创建策略，禁止跨角色复用。旧自动策略的轮转记忆 last 由宿主管理，新显式策略仅依赖本人当前投影和随机坐标。
- 主种子 17 不变。streams_for 在存在条件规则或显式 utility 策略时使用 seed 驱动 policy。做单因素比较时保持相同 streams、episode 和其他角色配置。物理重放验证实际动作及结果，宿主另行锁定含偏好和策略的源数据。授权投影之外的真实状态不作为私有估值输入。

## 字段

个人 utility 最多 32 个不同项，每项 weight 为 -9999 到 9999 的整数，正负可并存。类型和引用如下。

| kind | 引用 | 本人当前值 |
|---|---|---|
| score | 无 | 本人进度 |
| energy | 无 | 当前硬预算 |
| meter | ref 为指标 ID | 本人指标 |
| goods | ref 为物品 ID | 本人持有量 |
| supply | ref 为消耗品 ID | 当前剩余硬资源 |
| relation | ref 为关系 ID，peer 为其他实体 ID | 本人对这一对象的记录 |

每席最多 128 条 forecasts。kind 对应具体行动阶段，如 ask、yes、finish、task、take。action 是作者行动编号，move 用目的地编号。peer 是数字对象 ID，省略或 -1 表示通用预测，对象专用优先。必须匹配该席静态动作描述。缺少整个预测的行动估值为 None，不能当成零。changes 是完整的主观增量表，未列出的非硬成本项表示作者明确预期不变，空数组表示只计算成本。使用与 utility 相同的 kind、ref、peer，以有符号整数 delta 替代 weight。禁止重复项或手填 energy、supply 变化。硬成本按编译规则自动扣入预测一次。数量档按单位预测乘数量，菜单已含总精力成本。预测不会自动看穿隐藏成功条件、替代对手决策、兑现承诺或推算周期重置。

## 玩家、代打和试演共用接口

```python
from megumi.worldkit import (
    compile_world, policies_for, streams_for, utility_for, estimates_for,
)

w, names, menu, signals = compile_world(d)
seats = policies_for(d, names, menu, signals)
s = w.session(17, seats=seats, streams=streams_for(d, seed))
v = w.observe(s, authorized_name)
current = utility_for(d, names, signals, v.info)
deltas = estimates_for(d, names, menu, signals, v.info, v.legal)
```

current 为本人已知存量的加权和，未设偏好或缺少所需读数时为 None。deltas 是合法单项 ID 到预计效用增量的映射，无偏好时为空字典。使用实际 view.legal，不能传入整张菜单。结算后重新观察，用新旧 current 之差展示本人结果变化，可能包含对手动作、到期效果或周期重置，不代表某项行动的因果贡献。不要把存量逐步相加。偏好、预测、策略记录和检查点属于宿主或获授权的本人，不能写入他人视角或公开回放。

utility 策略用 PlanSpace.extend 逐次追加当前可行的最高正增量。同一预测每步使用一次，包括共享通用预测的多个对象或数量档。独立对象的独立预测可同时入选。只在分项增量可相加时适用，这一贪心近似不搜索全局最优组合、共同触发奖励或未来路径。不得对同一收益在多条独立预测中重复声明。

自动策略决策后读取 seats[name].trace[零基步号]。reason 为 chosen 时 parts 列出选择顺序、单项 estimate 和 ties，外层 estimate 为总预测。no_candidates 表示无合法非静默候选，unknown 表示候选全无可用估值，wait 表示至少一个候选有估值且没有正值。三种等待均提交 idle。界面可把未知候选与明确非正值分别展示。手动输入不自动生成策略记录。

## 复验

启用 MEGUMI_SANDBOX_MODE=1，安装同目录 wheel 后执行 python -I utility_probe.py。Pyodide 加载运行时与依赖后执行 await runpy.run_path("utility_probe.py")["verify"]()。utility.json 为三席、双行动、隐藏条件样例。逐项验证正负权重、仅换策略、仅换个人偏好、三席轮换人类代打、隐情非干扰和重放，基线指纹为 9e28775644f0cb8c197f3a25bff7e05e。
