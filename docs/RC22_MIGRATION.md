# WorldKit 2.0.0rc22 回应阶段

安装同目录 wheel，浏览器同步替换 manifest.json、browser-sdk.zip。用 SHA256SUMS 核验，并按 capabilities.json、authoring_spec.json 检查 replyOnly 和 forced_idle。旧世界缺省不启用，三层信道、开局抽样与普通阶段不变。新字段需 rc22，修改阶段后重建回放。请保留旧包验真旧局。

## 三人最小工程

打开 response.json，运行 `python -I response_probe.py`。response.concurrent.json 增加第三人的主动邀约。对照 response.vectors.json 检查两组指纹。六步包含三对开口和回应。

```json
{"rounds":6,"cycle":{"phases":[{"active":[0,1,2]},{"active":[0,1,2],"replyOnly":true}]}}
```

在普通阶段用 near 为 true 的 ask，按发起当步行动前的位置判断同地。收件人依自己所见、费用、策略自主选择。回应阶段须列全席，不能把某个人永久当作听众。每次回应占用正常行动槽并按实际行动扣费。沉默也真实过一步。两步均写入回放，不能在第一步决定前读取第二步回复。选择交互角色不改变时间表。

## Lab 停步合同

保留 HumanSeat 和正常的 s.stream。第一步提交玩家完整合法计划，结算后读本人新投影。如果下一步是作者标出的回应步，且只有一位人工席，可按下例合并一次显示。多人工席按各自授权逐一收集，不能越过尚未提交的席位。

```python
from megumi.worldkit import forced_idle

view = w.observe(s, role)
phases = d["cycle"]["phases"]
if phases[view.step % len(phases)].get("replyOnly") and forced_idle(view):
    async for event in s.stream(actions={names.index(role): ["idle"]}, max_steps=1):
        pass
    view = w.observe(s, role)
```

只使用刚获取的 PlayerView。forced_idle 对活跃且唯一完整计划为单项 idle 的 WorldKit 席返回真，普通步同样可查询。支持枚举和紧凑计划。非活动席、终局、存在任何选择时均返回假。函数只判断，不提交也不推进。不能按推荐结果、菜单按钮是否显示或对方是否愿意答应来代替此判据。若只剩一个非空行动，仍由本人决定。保留两次结算间的消息和回执，用 evidence_for 读取合法内容。不能把宿主 stream 的他席决定直接发给玩家。

## 哪些动作会保留

* 回应阶段通常推迟新的 ask、task、offer、loan 和移动。保留同意、拒绝、暂缓、迟答、收尾、接受或谢绝报价、取消流程和已建立请求的授权、撤销、支付、领取等。仍须满足原有合法性。多次同时来信不增加槽位，单槽可能只能回复一人。玩家可选择沉默。未见回复不等于对方明确拒绝。
* 主动行动可声明 interrupt 为 true，允许其在回应阶段按原门禁参与选择。含 inbox 的行动门禁和 every 大于 1 的周期行动也保留。只写策略 history 不会赋予行动资格。依赖短暂地点、可变阈值、资源争用、政策规则的其他机会，应由作者显式标记 interrupt。不会推断未来的最后可行时刻。
* 对有明确 deadline 的任务保留截止步。请求和报价预留应答步，follow 另留收尾步，延迟流程预留 duration，未写期限时按局末倒算。路线保留 lastStep 或多步通行最后可出发步。普通无窗移动和未指定截止的即时任务不会仅因到达终局而解锁。预算、位置、已见证据和时限始终优先。
* 远程 ask 可设 near 为 false、hold 为 true 和 holdSteps。收到后由对方实际执行 hold，才有延长答复机会。没有额外的网络延迟或冻结时钟。付款与承诺仍用原有结算机制。hold、process、路程、history、deadline、阶段索引均需按真实引擎步重新核算。rules.phase 是从 0 起的周期内索引。cycle.refill 为 true 时能量在完整周期后恢复。

底层 world.schema.json 增加可选 runtime.phases[].defer，将非静默行动键映射到一个例外步号。0 表示该阶段一律推迟，正数表示从 1 起的绝对例外步。例外仅取消该阶段附加限制。WorldKit 负责生成此映射。PlayerView 与 replay Schema 无变化。原有调试和私有复盘协议见 RC21_MIGRATION.md。

独立安装 531 项测试通过。CPython 与 Pyodide 对普通回应、并发来信、换人、离开、恢复与分叉指纹一致。额外 CPython 回归覆盖迟答、承诺到期、争用、收件门禁、截止、计划、路由和隐藏状态。探针使用本地规则，未调用模型或部署产品。
