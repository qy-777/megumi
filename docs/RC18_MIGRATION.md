# WorldKit 2.0.0rc18 · 工程装配、行为证据与路线

rc18 修正 rc17 仅运行时发现的无对象规则。rules 的 peer 是目标实体，source 是观察来源，两者不能互换。对于 move、idle、offer、cancel 或非定向 task，peer 必须为 -1。task 的 action 为 -1 时，只要展开分组后该席有一条能指向此对象的定向任务就保留。地点、时间、资源、送达和其他动态条件仍由实际决策时的菜单裁定。authoring_spec.json 的 peerBinding 列出约束。project.vectors.json 的 stale.result 给出反例预期错误。

在独立环境同时升级同目录 wheel、浏览器包和 manifest，校验 SHA256SUMS。原生世界、PlayerView、重放 Schema 沿用 rc17。WorldKit 只接收数据，SDK 不打开工程路径、不解压、不加载脚本。单文件继续用 compile_world(d)。角色效用与有向记录见 RC16_MIGRATION.md、RC15_MIGRATION.md。

## 可直接消费的作者包

- authoring_spec.json 与 authoring_spec() 相同，列出工程结构、字段、引用、枚举、数组边界与条件树约束。它是结构索引，跨字段合法性和沙箱工作量须由 SDK 验证。展示注解的内容与外层 project 包装由产品 Schema 校验。
- project.files.json 为路径到 JSON 原文的映射，可以直接传入下方 API。project.json 是同一工程合并出的原始 world。project.vectors.json 含来源、真实逐步诊断、指纹和两条错误/失效用例。project_probe.py 只依赖安装好的 SDK。
- 安装后启用 MEGUMI_SANDBOX_MODE=1，运行 python -I project_probe.py。Pyodide 加载浏览器运行时和依赖后执行 await runpy.run_path("project_probe.py")["verify"]()。预期指纹 7aa58929d5cae68684f17ca78397dafb。

```python
from megumi.worldkit import (
    assemble_project, source_for, validate_project, compile_world,
    policies_for, streams_for,
)

async def audit(files):
    result = validate_project(files)
    if not result["ok"]:
        return result
    d, origins = assemble_project(files)
    w, names, menu, signals = compile_world(d)
    seats = policies_for(d, names, menu, signals, diagnostics=True)
    s = w.session(17, seats=seats, streams=streams_for(d, 19))
    async for event in s.stream(auto=True):
        pass
    return seats["r4"].diagnostics[0], source_for(origins, "people.1.rules.2.priority")
```

## 文件协议

files 是 Python dict，键为大小写敏感的相对路径，值为严格 UTF-8 解码后的 JSON 字符串。必须保留原文，否则无法发现重复 JSON 键。根部唯一清单 manifest.json 示例如下。

```json
{"format":"megumi-worldkit/1","modules":["parts/base.json","parts/roles.json","parts/actions.json"]}
```

各模块根部直接放 world 字段。按清单顺序拼接 people、places、actions、meters、stock、relations、routes。每条都要显式整数 id，范围 0..999999，同类唯一。其他顶层字段整体归一个文件，即使值相同也不能重复。不可拆分同一行并覆盖部分属性。引用使用 ID，保留行顺序以保持席位、信号、旧策略平局和回放坐标。没有路径导入、嵌套清单或 $ref 执行机制。将合并结果作为外层 project.world 即可恢复单文件。

最多 64 个模块，路径最长 160，合计 4194304 字节，所有 JSON 合计 65536 个值，最大深度 32。目录和文件名仅用字母数字、下划线或短横线，扩展名 .json。拒绝大小写重名、遗漏、多余文件、路径穿越、保留设备名、重复键与非有限数。Lab 必须在解压前独立检查 ZIP 条目数量、大小与重名、链接、路径、加密等；映射已经丢失 ZIP 层信息。不要把 ZIP 文件名、作者提交的逻辑或素材作为运行时脚本。

assemble_project 做数据装配和语义校验，失败抛 ProjectProblem，带 file、field 和异常消息。validate_project 额外执行真实编译而不启动模拟，失败返回第一条错误 {"ok":false,"errors":[{"file":"...","field":"...","message":"..."}]}。字段是从零开始的点路径。source_for 以最近来源前缀映射到文件内路径。缺少全局必填字段且无对应文件，或整体工作量超限时可能只定位到清单或相关区段。已有校验器报告到行或规则组时，无法保证定位到叶子。

## 诊断与权限

宿主确认作者权限后才可开启 diagnostics=True。默认 Local.diagnostics 为 None。审计内容仅保存在当前策略实例，不写入世界、PlayerView、公开分享、随机流或回放。不要把所有席位的记录发送给玩家。换席、重启或恢复时由宿主分隔策略记录，历史证据不由 checkpoint 自动保存。

每个实际决策步记录 seat、turn、strategy、legal、passes、intent、reason。intent 是策略选择，实际执行与到账请核对结算事件和授权收据。未激活、人类接管或等待输入的席位可能没有记录。组合计划每次追加有独立 pass。规则记录含零基 rule、priority、weight、本人可选项 legal；condition_missed 可查 failed 与短路前已计算的 checks，no_legal_candidate 表示没有符合该规则且可选的行动，rank_filtered 表示本人记录未过门槛。selected、lower_priority、weighted_out 表示选中、被更高优先级压过及同级加权落选，winner 标明实际胜出的规则。utility 策略另有 utility 记录。诊断不重跑策略，不推断隐藏条件或替人预测未发生结果。

## 路线

```json
{"routes":[{"id":3,"source":10,"target":30,"cost":1,"duration":2},
           {"id":9,"source":30,"target":70,"cost":2,"travelers":[4]}]}
```

未配置 routes 时保留 travel 的旧直达行为。配置后仍保留必填 travel，实际移动只使用声明的有向边和各边 energy 费用，共用 moveSpend 硬成本。SDK 复用 Space/Path 降级与原生时钟，每步仅有一个 travel_slot。只在同一出发点按合法预算、剩余时间和 travelers 白名单准入。省略 travelers 表示全员。无自动反向边、寻路或自动连续出发。拒绝空路网、重复有向端点、自环、空白名单、未知地点、未定义边字段和非整数步长。cost 为 0..99，duration 为 1..9999，默认 1，最多 56 条边。

menu 中移动的 index 仍为目的地 ID，附 route、source、duration。用 w.observe(s,name).legal 或实际 PlanSpace 判断当步可选性。本人 info.visible["loc"+name] 返回地点 ID，-1 表示在途。原生 loc_ 前缀字段是内部枚举序号，不能当作作者 ID。在途不满足同地条件，仍允许不受地点限制的行动。单步在本步结算更新，多步于 t+duration 步初到达，须为到达步预留时间。规则和预测按目的地匹配，不能为不同起点到同一目的地分别填写预测。

## 作者验收与限制

| 分类 | 可复核样本 |
|---|---|
| 已支持 | project_probe.py 第 0 步，优先级 9 条件未满足，6 选中，2 虽有合法行动仍败给 6。位置 10 → 在途 → 30 → 70，精力 4 → 3 → 3 → 1。关闭诊断连续运行与开启诊断并恢复得到完全相同的事件和 V4 包。 |
| 已支持 | tests/test_project.py 的 test_concurrent_exchange_only_one_winner 中两名买家都能提交，只有优先买家获得唯一物品，两方收据分别失败、成功。test_private_response_window_expires 中第 1 步能答的请求，等待到第 2 步时已不能回答。可选行动不保证结算成功。 |
| 明确拒绝 | 从清单与映射同时移除 parts/end.json，指向行动 21 的引用定位到 parts/worker.json 的 people.0.rules.4.action。只改展示名可保持物理配置哈希。引用编号变化时需同步改所有依赖，不自动猜测。 |
| 明确拒绝 | 将 parts/worker.json 的 people.0.rules.2.peer 改为 8，行动 20 没有个人对象。validate_project 返回该文件、people.0.rules.2.peer 和原因。修复时可恢复 -1 或改用该席确有权限的定向任务。 |
| 可能静默偏离意图 | 原样例规则 3 以地点 70 为目的地，开局 no_legal_candidate，到达 30 后可用。若有效时段与到达时刻错开，作者看到的可能是全程未执行。静态引用有效不能证明全局可达。重复使用旧 ID 指向同类型新行动，或改变模块顺序、平局和规则优先级，仍需核对完整轨迹。 |

Studio 的 Ink 工具只负责可信创作阶段的文案转换，本包不执行 Ink。原生 YAML 的递归映射和定义引用仍走原入口。作者工程与其共享模块名检查、去重和来源查找，运行共用同一个编译器、策略和 SDK。
