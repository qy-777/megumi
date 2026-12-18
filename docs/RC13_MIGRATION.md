# MEGUMI 2.0.0rc13 本地候选

从 rc12 升级请将 wheel、browser-sdk.zip 内的运行时与脚本、Schema 和 manifest.json 整套换用，核对 SHA256SUMS。仅 world.schema.json 有契约变化。用 World.from_yaml 复核权限与跨字段约束，JSON Schema 单独无法完成此检查。保留原候选和线上 pin。未要求内核升级或转换 V4 动作格式。历史迁移见 RC12_MIGRATION.md 等。

## 网页调用

在启用 MEGUMI_SANDBOX_MODE=1 的隔离环境运行。每局保存一个宿主 Session，界面仅拿授权后的 World.observe 结果。操作事件流、全局规则、初始状态、物理回放和含私有上下文的检查点均由可信宿主保管。校验和无法代替签名，跨信任边界另做认证。

```python
from megumi import World, HumanSeat
w = World.from_yaml(text)
seats = {"hub": HumanSeat()}
s = w.session(71, seats=seats, streams={"channel": 11})

async def advance(actions=None):
    # actions 按 observe(s, role).info.actor 索引提交完整计划
    return [e async for e in s.stream(actions=actions, auto=True, max_steps=4)]

# 完整消费本批后，已结算且没有待提交输入的 PAUSED 边界可保存
# checkpoint = s.checkpoint(w.id, w.config_hash).model_dump()
# s = w.restore(checkpoint, seats=seats)
# FINISHED 后 wire = w.export(s).to_dict()
```

- max_steps 为正整数，按实际结算步计数。同步入口 s.events 参数相同。auto=False 默认只走一步。auto=True 遇缺输入、暂停、终局或切片上限即停。不可循环空转等待人工输入。快进只跳过显示，所有阶段包括无人阶段均推进时钟。断点恢复复演前缀，频繁快进应复用会话。
- rounds 是周期数。无 phases 时周期长 1 步，否则每项占 1 步。renewable 每步恢复，cycle_renewable 每周期恢复。remaining 含当前步。到终局仍未到期的进程不会再结算。
- 浏览器普通世界允许 1、2、13 步和更多阶段，超过 12 步按整局可重放工作量预检，限标准绑定。步数乘席数至多 3456，单席单步计划长度上界 512，事件估计至多 16384，投递至多 8192。另有矩阵、历史扫描、组合枚举、规则和调度成本检查。超限返回 sandbox_limit_exceeded 与具体指标。保守上界可能拒绝实际只走轻路径的世界。缩短切片不能绕过整局检查。批量评测、契约短跑及反事实批处理仍限制单次总步数 12。
- 沙箱禁用外部 Python 和联网模型。流每批有 8 秒协作式预算，宿主在两次取事件之间的等待不计。回放和投影也在检查点检查期限。超时可发生在已有步骤提交之后，重新观察进度，不盲重发。此机制无法抢占单个同步调用，公网仍应使用隔离 Worker 和宿主超时。若整局超时，切片不能保证完整回放可在同一设备通过。

## 合法尝试与证据

runtime.availability.<动作>.condition 和 blueprint.pairs.<族>.condition 接受一棵树。每节点恰有一项，all 或 any 接非空数组，not 接单节点。叶子为 received、at_least、below 或 remaining。与旧门禁逐项取交集。深度至多 16，节点至多 128，动作族另限投影展开大小。树内字段和 sender 为具体名称。多条件无需拆分动作。

```json
{"all":[{"received":{"sender":"a","symbols":["0"],"within":1}},
        {"received":{"sender":"b","symbols":["1"],"within":1}},
        {"any":[{"at_least":{"ok":1}},{"not":{"below":{"temp":2}}}]}]}
```

received 检查本席已收到的历史，within 按引擎步回看，仍受 memory_window 的周期窗口限制。⊥ 只能证明接触，∅ 不可作为送达，0 是具体内容。相同叶子不消耗证据。not(received) 表示缺少该证据，不能推断对方没发。所有分支的字段须对全部动作持有者可见，包括短路和否定分支。未知状态只进入后果判定。

## 到期复查

runtime.systems.processes 为列表。每项占一个专用、初值为零的 initial_state 计时器。start 与 cancel 引用真实动作 ID，资格由动作所有者和门禁授予，按实际执行事件触发。若需限定本人，请独占相应动作。每个计时器仅容一个在途任务，未关闭时再次启动无效，硬成本仍扣。并行任务声明不同计时器。

```json
{"start":"start","timer":"timer","duration":25,"cancel":"cancel",
 "at_least":{"health":1},"success_add":{"points":3},
 "failure_add":{"points":-2},"cancel_add":{"points":1}}
```

在零基步 t 启动，t+duration 步结算。取消已在途任务优先于到期复查。到期按该步开局状态（含已触发的步初调度）检查 require 等值、at_least 下界和 below 严格上界。同一步普通补救尚未生效，须提前一拍。结果在结算后可见。success/failure 写值，三个 *_add 为有符号增量，同步增量相加，与同字段赋值冲突时报错。声明必须有成功效果。受保护的账本、转移存量、完成位与计时器不能作为增量目标。旧 effects.delay 仍只在步初执行预定 set_state，时长可超过 24。进程不会自动发送信号，反馈用授权字段。避免以公开反馈披露秘密。

## 验收

在交接目录的干净环境安装本地 wheel，启用沙箱后运行 python -I long_session_probe.py，或在 Pyodide 加载运行时后 await runpy.run_path('long_session_probe.py')['verify']()。纯数据 long_session.json 为相同世界。三台设备，3 周期 × 20 阶段。双证据后在步 1 启动，步 2 修复得 3，改为步 26 修复得 -2，步 26 取消得 1。正常路径一次推进至待输入、逐步断点、每批 7 步的 V4 物理指纹均为 65033fbf5684328290aef753cae19f71。仓内 tests/test_long_session.py 另含越权、争用、超限、恢复与短局反例。
