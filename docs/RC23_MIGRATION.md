# WorldKit rc23 与私有验真 1.0.2

使用同一发布版的 wheel、浏览器包、manifest、Schema 和 authoring_spec.json。检查 authoring_spec().get("capabilities", {}).get("planning")。未启用规划的世界内容无需改动。确认消费锁后将 project 包装的 runtime 改为 2.0.0rc23。rc22 仍配验真 1.0.1。新版不会覆盖旧包。

## 复做最小例

安装 wheel，执行 `python -I planning_probe.py`。也可把 planning.json 和下面配置交给同版 worldkit_audit.py。结果只给获授权的作者。

```json
{"role":"r1","seeds":[0],"branches":[{"step":1,"actions":["idle"]}]}
```

第 1 步 r1 放弃眼前的任务 9，走两段路，中间经过仅回复阶段。第 5 步尝试邀请，第 6 步收到拒绝，第 7 步选择任务 10。调高第 2 段费用到 3 或把邀约 deadline 设成 4，首步改做任务 9。关掉 2 到 1 的发现时收不到拒绝，不能据此启动拒绝退路。

## 每席按需启用

* people[i] 设 strategy 为 plan，horizon 为包括现在的 1 到 12 个物理步，要求全局 slots 为 1。没有指定玩家。若配置了 rules，合法匹配的显式规则优先（包括等待），不受预测偏好限制。未命中才规划。
* utility 是个人线性估值。forecasts 用既有 kind、action、可选 peer 和 changes 指明一次行动的主观增量。硬消耗自动计费。准备任务也要写预测，可用空 changes。移动默认仅按硬成本计，禁止另写收益。缺预测的行动不参与估价。未获准的效用读数导致等待。正净值优先，其次较早完成、较少移动，同分首步用策略坐标抽取。每次只提交首步，后续重新求解。
* 近距离 ask 或定向 task 的具体 peer 可配 meetAt 地点，表示本席预计可尝试会面。固定地点也可由动作 place 指定。看到对方在场可提前行动。地点预测不会授权隔空联络。ask、offer 按尝试估值，不把对方接受、到账或未来反馈写入预测状态。
* 非移动预测可加 attempts（1 到 99），按种类、动作和实际对象限制本席策略尝试次数。计入本人已执行事件，包括人工控制和未成交尝试。只对配置席新增可选 PrivateInfo.own_counts，由历史投影重建，按 SDK 行动 ID 计数。玩家仍能手动合法改选。
* 预测可设 history，语法同本人规则，逐步老化已收证据，不插入未来回复。每种动作与对象每条估计路径至多计一次，数量变体共享。跨决策可重复的动作应按需设 once 或 attempts。退路是另一条预测，可按已见答复启用。
* 提前规划支持路线、等待、跨阶段和精力重置、供应消耗、简单确定性本人任务及 requires、时间地点和完成条件。复杂嵌套门禁、过程、回复、承诺管理和接单只在当步实际合法时估值。定向、隐情、交易等不确定动作终止该条预估路径。未来不模拟他人、争抢、规则覆盖或新消息。未来门禁保守筛选，可能漏掉机会。每次最多检查 4096 条候选转移，截断时用已找到的最佳路径，无全局最优保证。远期规划不会改变合法菜单、预算、真实得分或结算。
* policies_for(..., diagnostics=True) 的本人 diagnostics[turn] 中，reason 为 rule 时查看 passes，否则查看 planning。path 项含从 1 起的 step、运行时 id、kind，非活跃步 id 为 null，移动含 arrival。estimate 是预估净值，expanded 是已检查候选数。limits 包含 history、attempts、unpriced、future_gate_or_response 或 transition_cap 时说明部分候选未纳入。实际结果用 views_for、utility_for、收据和授权 audit_events 核对，不把估计当结果。
* branch_once 对旧式 mode 轮换在原坐标逐席重建内置策略前缀。相同意图推进游标，不同手动选择保留原游标。计划策略每次按投影重算。普通物理 replay 只核已提交历史，普通 restore 不恢复任意私有控制器，自动分叉不会重发外部调用。人工前缀没有操作者身份，不能据此证明原控制器的内部记忆。未来外部输入也不会自动沿用。

## 公开重建

完整克隆后切换到 engine-v2.0.0rc23。沿用 STABILITY.md 的干净环境和 SOURCE_DATE_EPOCH，把安装命令中的 rc22 改为 rc23，构建浏览器后执行 `python -I tools/build_author_audit.py 1.0.2`，再执行 `node tools/check_worldkit_audit.cjs dist/audit-1.0.2 dist $env:PYODIDE_DIR`。原有主题的静态示例沿用公开 engine-v2.0.0rc22 同名资产。新例、探针、作者规范与两种运行制品均来自本标签源码。
