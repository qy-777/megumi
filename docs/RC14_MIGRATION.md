# MEGUMI 2.0.0rc14 本地候选

从 rc13 升级时，整套校验 SHA256SUMS、wheel、manifest.json 和 browser-sdk.zip。三份底层 Schema 与 rc13 相同。可选模块 megumi.worldkit 只依赖公开 SDK 和标准库。原生 World.from_yaml 继续接收原生世界，创作层 v2 数据使用下列入口。

## 共用编译和策略

```python
from megumi.worldkit import compile_world, policies_for, streams_for

async def simulate(project, seed):
    d = project["world"]
    w, names, menu, signals = compile_world(d)
    policies = policies_for(d, names, menu, signals)
    s = w.session(17, seats=policies, streams=streams_for(d, seed))
    async for event in s.stream(auto=True):
        if event["event"] == "step_settled":
            pass  # 可信宿主可在这里收集进度
    wire = w.export(s).to_dict()
    w.replay(wire)
    return wire["fingerprint"]
```

- project 的 type 为 project，runtime 由宿主锁定到 2.0.0rc14。保持内部 world 数据、列表顺序和 ID 原样。可直接传无包装的 world 对象给 compile_world。支持已发布的 megumi-lab-creator/2 标识或无标识的 v2 输入。标题、展示名、台词、结局文案可省。hold 的真假仍决定待确认选项。
- resolve(d) 展开职责分组和交易候选，validate(d) 验证引用、权限、成本、期限与规则，成功返回原输入。compile_world(d) 内置校验，另经 World.from_yaml 验证物理语义与沙箱负载。Problem 是带 field 属性的 ValueError，check(ok,field,why) 可复用。沙箱资源拒绝保留原 SDK 异常。策略规则只用已授权的观测和合法计划。
- 名单按 people 顺序生成，名字为 r 加十进制 ID。menu 是按席位索引的动作描述表。signals 是按信号编号索引的语义表。二者供宿主编译和策略使用，实时合法性以 w.observe(s,name) 为准。对外仅返回已授权的 PlayerView。不要公开完整源数据、事件流、策略 trace、检查点或重放包。
- 每局重新构造 Local 实例，勿跨席或跨局复用。mission_id(visible,seat) 与 objectives(visible,seat) 仅传本人投影。strict、组合选择、阶段匹配、同优先级权重和默认行动顺序沿用 v2。替换真人或受控选手时，在创建 Session 前替换相应 policies 条目。恢复外部策略的进程内记忆由宿主负责。
- 主种子固定 17。streams_for 的 seed 是无符号 32 位整数，initial 用 seed，有任一席规则时 policy 用 seed，否则用 17，detection 低于 100 时 channel 用 seed，否则用 17。创作层 rounds 表示总步数，显式周期必须完整覆盖。无周期且不超过 12 步的旧世界保留原阶段坐标。该编译器沿用 v2 规模与行为约束，原生 SDK 上限不变。
- 不提供界面、snapshot、run、样例库、产品验证文案或项目包装器。产品自行负责外层版本、内容哈希、界面校验和分发。共用世界由独立内容仓锁定。

## 独立复验

安装同目录 wheel，设置 MEGUMI_SANDBOX_MODE=1，执行 python -I worldkit_probe.py。Pyodide 加载浏览器运行时和依赖后可执行 await runpy.run_path("worldkit_probe.py")["verify"]()。worldkit.json 是同一个无展示字段的最小世界。三席私有请求、条件回复、交割和重放预期指纹为 cf7248217da0ce6036b029086346cad8。

以发布版两份 project 的原 world 输入、全 Local 席位、主种子 17 对照。每行依次为 seed 0、17、91、4294967295 的 V4 指纹。

| 世界 | 0 | 17 | 91 | 4294967295 |
|---|---|---|---|---|
| court | af5e2677a4b0d66b5e62838c5f202876 | 3a4e2269b38abfdc4556dd24b3855c5b | d9aad2473668970972704b0745a3bf36 | ebb46d27e806d15be1082103b6882ee8 |
| signal | 374a95763eb4511dcff53675567f49b3 | feea8df3c2a13b9bbf6b22017f5d88d7 | 7c716e192211bab7227d0d1b9c5c8104 | f3bc234829f47893681d4b80b9bffcb9 |
