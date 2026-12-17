# Studio 作者与播放器契约

## 一个世界，多个读法

单文件作者仍可只写世界规则。目录作者使用 world.yaml 和可选的 ui.yaml。两份根文件都支持 modules，文件名相对 Mod 根目录。下面是可直接拆分的例子。

```yaml
# world.yaml
rounds: 2
modules: [parts/seats.yaml, parts/actions.yaml]
```

```yaml
# parts/seats.yaml
definitions:
  small: {slot: 1}
actors:
  first: {budget: {$ref: small}, actions: [say, idle]}
  second: {budget: {slot: 0}, actions: [idle]}
edges: [{source: first, target: second, detection: 1}]
runtime: {renewable: [slot]}
```

```yaml
# parts/actions.yaml
actions:
  - {id: say, cost: {slot: 1}, signal: 1}
  - {id: idle, cost: {slot: 0}, signal: null}
```

- 模块仅允许 parts/ 内的 YAML。映射按声明顺序合并，数组由一个文件完整定义。保留角色与动作声明顺序，同名叶子、重复路径、递归引用、软链接和目录穿越会被拒绝。每份根文件最多引用 64 个模块，展开后仍受 32,000 字符限制。
- definitions 的作用域是该份根文件。引用只能是单独一个 $ref 字段，值为同域定义名。不能指向 URL、Python 或另一份配置。定位错误时先看模块路径、字段路径和 #定义名。跨字段约束可能列出多个来源。
- UI 文案直接写在 ui.yaml。通用外观放在 protocol 下，例如 `protocol: {layout_preset: desk_panel, theme: {accent: '#925b34'}}`。原有顶层写法和 ui/protocol.yaml 仍通过同一个校验器。重复或冲突声明应在源文件中消除。
- 分享用的 ZIP 可携带模块。内置导出会展开配置，适合复现和分享。若要协同编辑，请一并保存原始分件目录。链接子局要另带对应的世界目录。

## 权限与回放

世界能力决定运行入口。会话控制器将私有记录、合法菜单、资源余量与公开文案投影为只读 PlayerView。逐句阅读、查看历史和排列计划均不触发决策。引擎收到的是合法菜单中原有的完整组合，包含重复动作及规范顺序。选择一个动作后，只有可扩展为合法组合的项仍然可选。

可见事件用物理步、稳定发件人和该接收者可见的同源序号定位。漏看的事件不占序号。仅知接触时只能显示已授权的场合、参与人和缺失说明。收到的信号以接收值查词典，禁止从真值或其他信道拼出私聊。完整账本和反事实属于终局复盘。多人同屏的交接提示只用于避免误看，无法防止设备持有人主动检查本地数据。

同一物理配置的界面变化不会改变物理历史指纹。重放仍校验已安装的协议、世界配置、角色顺序和物理钩子。在界面切换阅读偏好不会改动安装配置。直接修改已安装的 layout_preset 会使旧存档拒绝载入。修改调参值会改变实际的世界规则。

## Ink 离线工作流

在 studio/web 下执行 `npm ci`。可信作者在 studio/authoring/council.ink 编排开场和回合文字。用命名段 opening_席位ID、round_数字，段尾使用 Ink 的 END 跳转。输出不允许悬而未决的选项，玩家选择完全由 MEGUMI 合法菜单提供。

```shell
node ink-scenes.mjs ../authoring/council.ink ../templates/council_1627/parts/prose.yaml
node ink-scenes.mjs ../authoring/council.ink ../templates/council_1627/parts/prose.yaml --check
```

只分发生成的纯 YAML。Ink 属于开发依赖。浏览器构建检查依赖图并拒绝引入 Ink 编译器或运行时。服务器、SDK 和重放均无需 Node。

## M4.2 舞台槽位

两套示例都可在开局或局中切换简洁、逐句阅读、决策桌面。保留同一会话、同一视角和未提交的计划。声明了 stage 的模板默认逐句阅读，使用 `protocol.layout_preset: desk_panel` 时默认打开决策桌面。无 stage 时仍用原有轻量界面。

| 内容 | 修改位置 | 读取规则 |
| --- | --- | --- |
| 大厅封面 | ui.yaml 的 stage.cover | 也用作缺少分场背景时的后备 |
| 分场背景 | parts/scenes.yaml 的 stage.backgrounds | 键为从 1 开始的逻辑轮数 |
| 人像 | parts/cast.yaml 的 stage.faces | 键为席位 ID |
| 发言表情 | parts/cast.yaml 的 stage.reactions | 按说话者和接收者实际收到的符号取图，未发现的事件不参与选图 |
| 自己的状态差分 | parts/scenes.yaml 的 stage.poses | 席位 → 该席可读字段 → 字符串取值 → 文件名。编译时拒绝未授权字段 |
| 待办 | parts/scenes.yaml 的 stage.tasks | 按逻辑轮列出公开事项，不查询其他席位行动 |
| 报告和私信 | parts/scenes.yaml 的 stage.routes | kind 可为 report 或 private，分栏只作用于已收到的事件 |
| 行动与反馈 | parts/choices.yaml | actions、stage.notes、stage.reminders、stage.resources |
| 终局 | parts/endings.yaml | 只有复盘期才核对真实行动和信道轨迹 |

在模板旁建 assets 文件夹，直接放入 JPG、PNG 或 WebP 文件。文件名以英文字母开头，主名不超过 49 个英文字母、数字、连字符或下划线。单图不超过 12,000,000 字节。缺少差分时回退默认头像，缺少头像时显示角色名。个人替换图也可放到应用显示的 portraits 目录。公网沙箱不读个人目录，压缩包上传另受包大小和纯数据限制。

- afterglow/assets/ 可放 room.png、screening.webp、hallway.webp、midnight.webp。状态变更用 tomoya_relief.webp 和 megumi_relief.webp。角色全表见 [立绘指南](AFTERGLOW.md)。
- council_1627/assets/ 可放 river.webp、hall.webp、ferry.webp、bank.webp、dawn.webp，人物按 regent.webp、clerk.webp、guard.webp、envoy.webp 命名。
- 只替换图片时，在大厅刷新图片。编辑 YAML 后热重载模板。使用 Ink 的段落请改 .ink 源文件后重新编译，避免下次覆盖手改的 prose.yaml。
- 未配置实际插图时可直接验收。逐句阅读页用上一句、下一句或直接看选项。决策桌面点候选行动添加，点已选项撤回。费用按服务端本轮返回的资源向量显示，规划合法后才可整体提交。
