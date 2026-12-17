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
