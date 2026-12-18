# WorldKit rc19 作者交接

基线 91f7652。安装此目录 wheel，浏览器取同目录 manifest.json 和 browser-sdk.zip。依赖由 manifest.requires 指定。世界、玩家视图、回放三份底层 Schema 保持不变。WorldKit 的作者字段另见 authoring_spec.json。运行时以 authoring_spec().get("capabilities", {}).get("channels", False) 判断能力。原工程可省略 channels，维持原随机坐标。

## 小上下文入口

- 先读 capabilities.json，按需读 authoring_spec.json 的 fields、references、minusOne、channels、extended。各计数是结构外界，组合仍受编译及沙箱限制。编辑器的展示字段不参与运行。
- invitation.files.json 和 funding.files.json 各含一份文件名到 JSON 文本的映射。manifest.json 在映射内表示作者模块顺序，与分发目录里的 SDK 清单分开。用 validate_project(files) 在目标运行环境编译，按 errors[0] 的 file、field、message 修复后再验。assemble_project(files) 给出平铺世界和来源表，source_for(origins, field) 反查。数组路径从 0 起，跨模块引用用稳定 ID。合并层只读数据，不读取本地路径或运行脚本。
- 盲改验证见 channels.vectors.json。将 actions.0.id 从 10 改为 40，先看到 parts/edges.json 的失效引用，修正 from 后再次通过。三组 override 均从原始文件分别开始。只改检测或披露时应重新编译。实际验收可运行 python -I channels_probe.py 和 python -I project_probe.py。Python 中使用 MEGUMI_SANDBOX_MODE=1 对齐浏览器。前者覆盖两个片段和 mixed.json 的 11 席 17 项混合工程，后者覆盖路线、规则落选及断点。
- 规则诊断使用 policies_for(d,names,menu,signals,diagnostics=True)，按本人 Local.diagnostics[step] 查看候选、条件失败及优先级。真实行动核对本席 info.previous 和菜单描述，实际结算核对 info.exchange_receipts、本人余额。宿主须单独授权调试，不向玩家分发工程、完整诊断或回放。

## 信道只改变所见

```json
{"channels":[{"source":1,"target":2,"detection":90,"disclosure":80,"shifts":[{"from":10,"to":11,"out":20,"base":0,"in":30}]}]}
```

channels 整表仅在一个模块定义。source、target 为角色 ID，至多一侧用 -1 表示全部非自身边，选择器不可重叠。detection 默认继承世界值，世界省略取 100，显式 0 有效。disclosure 默认 100。两者作用于该边所有获准事件，包括报价。未发现不生成可见记录，已发现但未披露只给接触。私下 directed task 和私下 ask 可选 trace=true 令其他人在探测通过时仅见接触。公开定向消息保留原对象，边的 target 指观察者。

shifts 的 from、to 为不同动作 ID，必须是同发起范围、同目标范围、同 public 和 trace 的定向 task，不能带 sizes。每个 from 仅允许一条，按表达 out、传递 base、理解 in 顺序在当前符号上逐层抽样。每层填整数百分比，默认 0，至少一层为正。例中若无反向规则，最终内容发生偏移的条件概率为 44%。链式映射可继续偏移。不要把不相关消息放入同一条链。接收方 identity 跳过 in，faithful 跳过三层，冲突配置拒绝。未经声明的任务、请求、承诺、交易均不会被替换。显式 inbox 条件可按听到的内容开放后续尝试，动作成本、效果和转账仍由真实行动决定。每个变体也是实际可选的动作，单独只可听见而不可发出的变体尚不支持。未做自然语言语义判断。

使用 compile_world(d) 得到 w,names,menu,signals，w.session(17,seats=...,streams=streams_for(d,seed))。有信道配置时 channel 流采用 seed。局内仅传 w.observe(session, name).info 给 evidence_for(d,names,signals,info)。内容行含 turn、sender、kind、action、target 和可选 quantity，接触行只有 turn、sender、contact=true。turn 是从零起算的引擎步。没有记录时无法推断是否发送。本人所见不能证明原话，也不能证明付款。仅授权复盘可用 w.replay(w.export(session).to_dict()) 的记录检查 channel_trace，键为发送席序号、接收席序号、事件编号，值依次为初值与三层输出。信号编号 0 是有效内容。用 async for 遍历 session.stream，浏览器不可嵌套启动同步事件循环。

## 计算边界

最多 64 组选择器，每组 32 个替换。显式非空层按每边每层完整符号表平方累计，超过 32768 格拒绝。原生沙箱另查文档、矩阵、历史、计划等实际工作量。信道可同请求共边，每层禁止其他符号进入受保护的提示，也禁止提示偏移出原义。未授予脚本、网络、动态读取或任意矩阵权限。

原结构外界为 10 席、8 地、16 动作。超出任意一项按展开量核算四类行动，最多 12 席、15 地、64 声明，移动与动作展开合计至多 64。移动按旅客与路线计，无路线按席位乘地点计。普通动作按发起者逐一累加目标数乘数量档乘 anyCheck 分支，另计取消。每对请求计入发起分支、两个反向回复、可选收尾、暂缓及两种迟答。交易计一次发起与每位买方的接受和拒绝，承诺计六项及可选索取。超过 8 席且启用 channels 或扩展规模的世界按完整菜单保留潜在消息、反向回复、收尾、交易和接触所需边。未启用上述条件的常规世界仍使用全网。12 席稀疏可用不代表全网可用。混合交易大世界、超长局及全部上限同时使用均无通过保证。后续资源拒绝以目标环境 validate_project 为准。
