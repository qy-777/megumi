# Studio 交互运行时

本地目录下的 world.yaml 可单独运行。旧名称 scenario.yaml 仍可使用，同目录有两者时优先读取 scenario.yaml。未声明 runtime 的传统模板保留原 Play、向量化 Tune 与原有求解器。大厅的混编测试盒可单独使用。只要声明 runtime，或 UI 含 narrative、relationships、endings，默认体验就使用座位会话。此时 Tune 用同一会话在 16 个连续种子上预览脚本座位得分。旧版求解结果不能当作新剧本的均衡。

## 世界配置

下列片段按需合并到已有世界。名称必须与角色、动作一致。缺省无需添加这些字段。

```yaml
runtime:
  dialogue: true
  parser: rules
  rules: {"确认": check}
  observation: [resources, channel]
  groups:
    internal: [a, b]
    external: [b, c]
  channels: {send: [internal]}
  initial_state: {ab: 0.4}
  continuation: {ab: ab}
  calls: 64
  tokens: 64000
```

- channels 按动作指定群组。发起者只向自己所属的指定群组发送。角色 actions 限制可用动作，每个座位都要保留免费静默动作。
- parser 可选 passthrough、rules、hook、model。rules 对整句精确匹配，未命中沿用原动作。hook 在可信本地 hooks.py 中声明 parse_dialogue(intent, info, legal)，返回合法动作 ID 序列，支持异步。model 使用该座位本次请求的服务配置，失败保留原动作。所有解析结果重新检查合法性。公网沙箱禁用外部模型与脚本。
- 调用通过模型适配器时，决策、修复及解析共享每局请求上限和保守的输入字节加输出预留预算。第三方服务给出的用量仅供参考。本地 Python 钩子运行任意受信代码，不受此调用计数约束。不要加载不可信的 Python。
- resources 传本人资源。channel 仅传与本人相关且可精确展开的三层矩阵，行列依次为零、一、仅接触。objective 仅在可信脚本提供 observe_objective(info_set, budget) 时传入其返回的向量。没有中间目标定义时不推断终局收益。
- continuation 从已结束的同一世界会话中选取数值字段，映射到下一局初始状态。没有声明时从头开始。

## 可选 ui.yaml

```yaml
narrative:
  background: "本局背景"
  rounds: {1: "第一轮"}
  contrast_card: true
relationships:
  title: "关系"
  keys: {a: {b: ab}}
endings:
  - {title: "保留余力", metric: remaining, op: gt, value: 1}
tuning:
  master_seed: 20261215
  presets:
    低干扰: {gain: 0.3}
  controls:
    gain: {path: edges.0.noise_scale.0, label: 表达误差倍率, default: 1, min: 0, max: 2}
    visible: {path: controls.visibility, label: 内容透明度, default: 0.6}
    exit: {path: theory.open_exit, label: 允许退出, kind: switch, default: 0}
```

矩阵从终局状态读取，不生成隐式关系值。未定义的单元格显示横线。称号取第一条命中，op 可选 gt、lt、eq。score 为首座得分，remaining 为首座各资源余额之和，internal_fraction 为全局内耗占比。noise_scale 最后一位 0、1、2 对应表达、传播、解码。按倍率调整二元矩阵错误概率，裁剪到单位区间后重算对角线。点击恢复默认会同时清除预设与种子覆盖。

## 会话与重放

POST /api/seats/start 接收 template、seats、seed，可传 settings、overrides、previous。POST /api/seats/advance 接收 session_id、command、actions、texts 和 credentials，后面三项按座位编号映射。模型凭据每次推进重新提供，可选 system_prompt。人类局只在终局展示完整决策说明。

混编导出 v2，包括解析后的动作、数值初态、调参覆盖和历史指纹。重放不重新推理，不保存台词原文、密钥或模型独白。独白、原始台词和耗时属于当场回顾，不由动作指纹恢复。POST /api/replay/import 只接受数据。纯解析钩子可用已决动作重放，依赖 Python 结算钩子的世界不在纯数据导入范围内。旧 POST /api/replay/export 仍走 v1 兼容协议。
