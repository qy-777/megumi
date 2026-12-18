# WorldKit 2.0.0rc15 · 本人有向记录和选人

从 rc14 升级时一起更换 wheel、浏览器包和 manifest，核对 SHA256SUMS。底层 World、PlayerView 与 replay Schema 沿用 rc14。作者数据由 megumi.worldkit.validate 和 compile_world 校验。仍然使用 project["world"]，保留其中的 format。无 relations 和 rank 的原世界无需迁移。

## 作者数据

在 world 增加可选 relations 数组。下面的例子统计本人收到的、行动编号 8 的同意回复次数。计数方向为观察者指向发送者，每个对象独立计量。只有 yes 信号可作本例证据，不能由同意推断履约、付款或实物到账。

```json
{"relations":[{"id":1,"name":"收到同意次数","start":0,
  "events":[{"action":8,"kind":"yes","scope":"direct","delta":1}]}]}
```

在 people[i].rules[j] 现有规则上增加 rank，保留其余字段。以下完整规则假设行动 8 是定向请求。角色设置 strict 为 true 且没有其他匹配规则时，所有人均不达标就静默。

```json
{"kind":"ask","action":8,"peer":-1,"when":"always","event":-1,"source":-1,
 "place":-1,"value":0,"priority":1,"weight":1,
 "rank":{"relation":1,"order":"max","at_least":1}}
```

- rank.order 为 max 或 min。可选 at_least 含下界，below 不含上界，均为有符号安全整数。先按原有条件和当前合法计划筛选，逐对象检查区间，再取极值。每次追加计划只在仍可追加的候选中选择。平分沿用编译后菜单顺序。仅配置 max 时全零会选首个合法对象，调整名单顺序可能改变平局结果。rank 不改玩家菜单、动作合法性或预算。
- peer 必须为 -1，候选动作须有对象。未命中时该规则退出，其他规则照常比较优先级和权重。strict 缺省时仍有原来的自动策略兜底。需要“只找帮助过我的人”时，选可验证的帮助信号，用专门的零初值正计数器配 at_least 为 1，避免用可抵销的综合读数代替曾经发生。
- 每个维度含唯一整数 id（0 到 999999）、可选展示名 name、可选初值 start（默认 0）和 events。至多 16 个维度，每维 1 到 32 条定义。start 和 delta 为 -9999 到 9999 的整数。每维同一 action 与 kind 组合最多一条。action 使用作者行动编号，未声明编号时沿用从零开始的下标。
- scope 默认 direct，计入指向本人的具体信号。seen 包含本人实际观察到的公开旁观信号。若公开定向消息发给别人，direct 不计。按发送者归属，每次收到一个匹配的具体信号累加一次，不按物品数量放大。整数 0 是有效信号，未察觉、仅知接触和未送达均不计。不同于物理真值，若信道失真则按收到的符号记。没有主动读取其他席的权限。
- 可选事件包括 ask 的 ask、yes、no 以及已启用的 hold、finish，定向 task 的 task，公开非定向 task 的 task（用 seen），deal 的 offer（用 seen）、take、pass，pledge 的 loan。无公开信号的账本变化和未广播的本人意图不属于事件。不可把收款、隐藏条件或成功判定伪装成可见证据。
- 记录只从本局当前投影中的历史派生。重复读取、暂停恢复不会再加一次。若授权历史截短，只统计仍可见的部分。配置本身由内容仓另外锁定，物理重放指纹不会认证策略源码或关系定义。

## 宿主接入

```python
from megumi.worldkit import (
    compile_world, policies_for, streams_for, relations_for, relation_events_for,
)

w, names, menu, signals = compile_world(d)
policies = policies_for(d, names, menu, signals)
s = w.session(17, seats=policies, streams=streams_for(d, seed))
view = w.observe(s, authorized_name)
values = relations_for(d, names, signals, view.info)
changes = relation_events_for(d, names, signals, view.info)
```

values 示例为 {"r7":{"1":2}}，键依次为对象 SDK 名和关系编号字符串，不含本人。无配置返回空字典。changes 示例为 [{"turn":1,"peer":"r7","relation":1,"action":8,"kind":"yes","delta":1}]，turn 从 0 开始。两个函数也接受 view.info.model_dump()。只传获授权的该席投影，禁止把宿主掌握的全部世界、所有席位读数、原始事件流、回放或检查点交给玩家。宿主负责鉴权与执行隔离。

参数试演可复用原接口。物理与菜单相同的一组试演复用一次 compile_world 的结果，每次使用新的 policies_for 和 w.session，完整消费 s.stream(auto=True,max_steps=4)，遇人工等待就停。改变物理规则、名单或行动顺序时重新编译，策略改动也须 validate(d)。对照实验固定主种子 17、相同 streams 和 episode，尤其注意原规则列表从空变为非空时 streams_for 会改变 policy 流。宿主自行限制局数和累计耗时。

## 独立复验

启用 MEGUMI_SANDBOX_MODE=1，安装同目录 wheel 后运行 python -I relations_probe.py。浏览器运行时加载后使用 await runpy.run_path("relations_probe.py")["verify"]()。relations.json 是最小四席例子。探针覆盖私有定向投递、自主选人、全零门槛、跨周期累计、断点恢复和 V4 重放，预期指纹 9f8e4f411ebb10b0c4ea97116a0d2f4d。原始接口与旧世界参考向量见 RC14_MIGRATION.md。
