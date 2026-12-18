# WorldKit 2.0.0rc20 接入与验收

基线 440784e。安装 megumi_engine-2.0.0rc20-py3-none-any.whl。浏览器使用本目录配对的 manifest.json 与 browser-sdk.zip。旧信道与工程说明见 RC19_MIGRATION.md，本页覆盖其规模与结算约定。世界 Schema 增加 Exchange.lottery_key、RuntimeOptions.visible_equal 与初始载荷字节预算。replay Schema 标注相同字节预算及原有 overrides 数量约束。PlayerView Schema 不变。有未决争用或修改过路网的旧世界需重新编译并重建回放，原回放请用原包验真。

## 先从证据入手

读取 capabilities.json，再按主题读 authoring_spec.json 的 extended、routeWindows、exchangeLottery。运行 python -I work_probe.py，结果应与 work.vectors.json 一致。在 CPython 设置 MEGUMI_SANDBOX_MODE=1 对齐浏览器。作者工程映射用 validate_project(files) 检查，通过后用 assemble_project 和 compile_world。首次失败给出模块与局部字段。整体资源门禁可能定位到 actions 或 rounds，结合报错的指标检查整个工程。

- payload.json 包含 160 个真实字段。每个字段都参与合法性检查和每次写入，V2 与 V4 都做断点、重放和分叉，超大值表必须拒绝。
- work.json 为 6 席 17 项、161 个绑定选项、33 个符号和 16 步的独立样本。可单独改信道，保留所有动作与对象。
- windows.json 和 late.json 只差最后一段的 duration。第 13 步开始绕行，第 14 步离开中间地点。第 15 步前者到场，后者仍在途。两者都只能扣一次该段成本。探针还检查位置标志、当事人收件、断点和第 12 步后的反事实分支。
- market.json 在一张报价内竞争。twin.json 的两张报价争用同一份期初库存。抽签结果仅给出尝试顺序，任一腿失败都不会拿走成交名额。行动硬成本独立结算。交换和承诺处理仍分先后，本版未把承诺和普通转移加入报价抽签。

## 有向路线

routes 是完整路表。没写的方向不自动补齐。firstStep、lastStep 分别默认 1 和 rounds，都是从 1 起算且含端点的引擎出发步。省略 travelers 表示所有人。同方向同一人窗口不得重叠。下例只列有关方向，工程应同时保留需要的其他方向。

```json
[
  {"id":0,"source":0,"target":1,"travelers":[0],"lastStep":12,"cost":1},
  {"id":1,"source":0,"target":1,"travelers":[1,2,3,4,5],"cost":1},
  {"id":2,"source":0,"target":3,"travelers":[0],"firstStep":13,"cost":1},
  {"id":3,"source":3,"target":1,"travelers":[0],"firstStep":14,"lastStep":14,"duration":2,"cost":1}
]
```

用 w.observe(s,role).legal 和本席 menu[role] 枚举当下可选路线。时间门禁编译为原生剩余步条件。失效窗口不取消已出发的行程。抵达步为出发步加 duration，跨期按 cycle.refill 处理。多步路线必须在终局前有一次到达决策，单步可在末步结算。途中 loc 为 -1，所有 at 标志为 0，无同地关系。其他无需同地的行动仍看自身条件。

## 作者侧唯一求路入口

仅离线求路需安装 wheel 的 author extra 或 networkx>=3.2,<4。浏览器不需要网络图库。编译和自动策略不会调用规划器。

```python
from megumi.worldkit import plan_route
v = w.observe(session, role)
result = plan_route(d, names, menu, v, 1, first_step=15, last_step=16)
```

session 可由 w.restore 或 w.resume 恢复。从当前前缀开始，按公开路表、本席预算与当前合法菜单搜索移动和等待。窗口要求在场，允许提前到达。返回 arrival、present 和 moves 数组，每项含 step 与 route。未列出的时刻等待或继续在途。无可行路线返回 None。last_step 默认 rounds+1，包含末步结算后的状态。传入 rounds 可要求可决策期内到达，是否有资格执行目标行动仍须查当步合法菜单。支持非活跃阶段、每周期恢复和能量成本。无显式路线、已在途、额外 moveSpend、搜索空间估计超过 500000 时显式报错。只处理单席移动，不预测他人、交易、剧情或干预后的未来状态。每次执行仍需复核当前合法性。

## 交易公平性与稳定身份

在参与竞争的 people 条目上固定 key，例如 "unitA"。它须为全局唯一 ASCII 标识符，以字母开头，其余可含数字和下划线，最多 32 字符。改名、重排或换 id 时保持 key，并修正原有 ID 引用。该字段还会作为 stable_actor_id 进入引擎随机坐标。不要从数组位置动态生成。不同 id 的世界配置哈希与完整轨迹不承诺相同。此处不变性针对同一批真实同意、同一次结算、同种子和相同库存下的竞争顺序。

```json
{"seller":0,"give":0,"get":-1,"amount":3,"price":1,"preferred":-1,"arbitration":"lottery","priorities":{"r1":2,"r2":2}}
```

priorities 键是当前买方 r<ID>，值为 0 至 9999 的整数，高者先，未写按 0。preferred 指定偏好是明确优先，不等于公平抽签，不能与显式抽签或优先表混用。未写仲裁时，同级共享扣款账户的买家自动采用稳定抽签，缺 key 会被拒绝。跨报价也检查买家共同付款账户。每个票据对应动作稳定 ID 与买方 key。使用 streams_for(d,seed) 和 w.session(17,...,streams=...)，初始化流种子、episode、结算步及票据在独立哈希域生成抽签顺序，不消费策略或通信流。可重放伪随机不保证少量样本均分，也不防作者挑种子。

宿主授权审计调用 arbitration_for(d,seed,step,action=None,episode=0)。step 为从 1 起算的结算步，action 可填交易 ID。返回潜在候选的 action、buyer、priority、draw、exchange。缺少同意、库存不足等可能使实际结果不同。空 draw 表示该候选无需抽签。只向当事人展示 info.exchange_receipts 和本人余额，切勿把全体候选或抽签值注入策略。原生 exchanges 可直接提供唯一 lottery_key，省略时争用按稳定参与者与授权动作组合生成标识，歧义拒绝。

## 资源与投影边界

扩展工程不再用全局 64 项展开门禁。64×12 只用于编译前拦截超大工作区。逐席仍检查含 idle 不超过 64，候选边不超过 64。原生沙箱继续核算动作原型、预算轴、每步实际可提交上界、事件和交付量、历史、计划与矩阵成本。大规模组合仍可能拒绝。长局共享矩阵核算限标准、至多 32 边、无动态矩阵或完整信道投影的可分族世界，按不同配置计驻留并预留逐边检查、三层采样和立方计算。未修改物理内核、沙箱公网开关和原有上限。

超过 128 个初始键时只移除无规则读取的派生位置标志。单步直达门禁改读同一位置值。保留被门禁和动作族读取的标志、账户、作者状态和已写入的完成记录。visible_equal 仅能把本人可见字段与常数比较，重建相同的 at 标志。原始状态映射和回放 initial 不再为派生字段的读取接口。128 是启动位置精简的阈值。世界编译、回放导入使用同一个初始载荷预算 7681 字节，按原来 128 个最长标识符加双精度数的紧凑 JSON 上界核算。按 ASCII 键和有限数值表示计费，预留可能的最长采样值。超过 128 个真实字段时，字段数与各席公开给本人的字段、派生标志数之和乘总步数不得超过 131072。二者均须通过，沙箱其它工作量检查仍然生效。settings 必须为空，overrides 保留 128 项及实际配置一致性检查。授权视图读取 info.visible，同场看 info.present，消息看 evidence_for，关系看 relation_events_for 与 relations_for，仅见接触不能补出内容和关系记忆。
