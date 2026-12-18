# 修订 2 · 选对象、组装、时间与快进

使用封板 SDK 2.0.0rc11。标准安装和验收命令见 README.md。cycle.json 是独立可运行的声明，cycle.cases.json 给出轨迹，menu.vectors.json 是 Python 和浏览器共享的 23 个点击向量。无需 UI、网络或自定义引擎。

## 最小宿主

以下片段在本目录执行。只控制 hub，其他设备采用世界中的 reactions。例中全部目标为设备，按 actors 建模。此例用固定轨迹模拟用户点击。

```python
import json
from pathlib import Path
from megumi import World, HumanSeat, PlanSpace, history_fingerprint

case = json.loads(Path("cycle.cases.json").read_text(encoding="utf8"))
world = World.from_yaml(Path(case["world"]).read_text(encoding="utf8"))
game = world.session(case["seed"], streams=case["streams"], seats={"hub": HumanSeat()})
events = list(game.events(auto=True))
for row in case["choices"]:
    view = world.observe(game, "hub")
    assert events[-1]["event"] == "waiting" and view.step == row["step"]
    menu = PlanSpace.restore(view.space)
    picks = []
    for action in row["picks"]:
        assert action in menu.extend(picks)
        picks.append(action)
    plan = menu.canonical(picks)
    assert plan and plan in menu
    events = list(game.events({view.info.actor: list(plan)}, auto=True))
wire = world.export(game)
assert history_fingerprint(world.replay(wire)) == case["expected"]["fingerprint"]
```

### 选对象和同刻计划

- 编译时保留动作 ID 到目标的映射，见 cycle.cases.json 的 targets。不可按下划线拆分任意用户 ID。展示时只取映射与当前授权合法菜单的交集。waiting.families 只在等待事件中提供已过滤的族提示。World.observe 不保证单独提供目标标签。目标列表还要按本次可追加动作再次过滤。
- pulse 使 hub 在步 1 看见三台设备的零值信号；只有 a、b 同地可选，c 不可选。分别单选 a、b 时，另一个设备收不到对应的私有请求。主动发收需要 actors 和有向边。仅声明 systems.entities 的设备不能直接作为 pairs 端点。
- 步 1 依次点击 poll_hub_b、sample、poll_hub_a。三次点击不推进世界。最终规范计划为 sample、poll_hub_a、poll_hub_b。每个 poll 消耗 1 energy、1 slot，最多一次。isolate 与每个 poll 同席互斥。族级 mutex=true 还会禁止同一所有者同时选该族两个对象。本例允许并选。
- 浏览器导入封板 action_menu.js 的 planMenu。每次点击后计算 `const {next, exact} = planMenu(view.plans, picks, view.space)`。next 是可追加 ID 的集合，exact 是当前可提交的规范序列或 null。确认时只提交 exact，不能逐项调用引擎。步或席位变化后丢弃草稿。不能通过预演其他席位的决定来生成提示。
- 互斥限制单席同时操作。不同席位争夺同一份存量要由结算规则裁决。动作本身可以有多个合法组合，不要把菜单当作所有组合都可行。

## 时间对照

本例 rounds 为 2，阶段宽度 5。所有编号从 0 开始。全局步 t = logical_round × 5 + 阶段下标。阶段只安排活跃席位，动作仍须满足门槛。计数器 remaining 含当前步，received.within 回看已结束的引擎步，memory_window 按逻辑周期分段。不得把这些数值统一标成天数或轮次。

|步|阶段|实际含义|
|---|---|---|
|0、5|sense|hub 同时校准，设备发脉冲，hub 当步不能根据新脉冲决定|
|1、6|dispatch|hub 组装并提交，a 同步选择 tap；双方不能看到对方暂存的选择|
|2、7|early|仅 a 可行动，配对族反向回应读取上一步的授权证据|
|3、8|later|仅 b 可行动。配对族的 received 已失效，用另行声明的 late 动作和两步证据窗|
|4、9|settle|无人行动，仍推进状态、处理到期效果并写入物理记录|

配对族 within 管理请求方等待期限，不能延长反向族固定的一步资格。late 只证明看见指定符号；此例 b 仅有一个回复步骤。重复支付或跨请求授权必须另用具名 commitments。若要第二步采用第一步证据，需要真正推进到下一阶段。

### 预算和延迟

slot=3 属于 renewable，每个引擎步的计划都受上限约束，步末不累计扣减。energy=7 不再生，跨阶段和跨周期共享，步 0、1、5、6 开头依次剩 7、6、3、2，步 7 剩 0。rc11 无独立的按周期自动重置硬预算开关。可见冷却和硬预算要分开。

步 1 的 sample 通过 delay=3 在步 4 开头写入 result。设备脉冲设置 busy，delay=5 在步 5 开头清零。若从步 1 起延迟 5 步，触发在步 6，不会自动对齐步 5。延迟限 set_state，不支持延迟 add。局外触发不会延长局长。

### 快进和保密

auto=True 依次执行自动策略及空步，遇到缺少输入的席位停下。不能替人擅选 idle。此例等待位置 0、1、5、6。step_settled.turn 是完成后的步号，连续为 1 至 10。宿主可以合并刷新或隐藏无人决策的界面，不能跳过物理步。快进不保证减少物理计算量。

生产中只向已授权席位提供自己的 World.observe。不要公开宿主事件流、对手提交顺序、等待队列、决策旁注、其他席位的动作族映射或完整重放。pending_is_private 用 ExternalSeat 分别先提交两种不同意图，在同一步比较尚未提交一方的完整视图和 waiting 数据，结算后才允许观察变化。

## Lab 周期回执

独立运行 `python -I check_consumer.py --cycle lab-cycle.json`。回执使用合成轨迹，字段如下。普通设备回执仍按 README.md 单独提交。

- protocol、revision、sdk 取本版索引。steps 为快进收集的全部结算后步号，waits 为快进实际等待输入的决策前步号。
- energy、slots 按逐步运行采集 hub 每步开始的资源数组，result_due 是首次可见 result=1 的步号。slow、fast 是分别完成重放后核实的物理指纹。
- dispatch_targets 为步 1 可选的 poll 目标 ID 数组。menu 按 menu.vectors.json 格式返回实际视图的 space 和每次点击结果，next 按字典序排序。
- pending_a 为 hub 分别暂存 poll_hub_a、poll_hub_b 时 a 的两个展示及输入摘要。pending_hub 为 a 分别暂存 tap、idle 时 hub 的两个摘要。每项取本席实际展示与决策输入的联合 SHA-256，小写十六进制。每对摘要必须相同。两次均从同一初始条件独立运行，不上传真实对话或密钥。

协议检查不会自动证明产品端采集真实。若尚未接线，应报告未验收。
