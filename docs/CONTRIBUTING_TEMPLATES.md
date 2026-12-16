# 给 MEGUMI 投稿一个世界

1. **克隆。** 按[快速启动](../studio/web/README.md)打开 Mod 库。克隆当前模板，填写新标题和唯一 ID。ID 以英文字母开头，后接字母、数字或下划线，最多 32 个字符。
2. **编辑与验证。** 打开本地 Mod 目录，在编辑器修改世界规则 `scenario.yaml` 和展示配置 `ui.yaml`。热重载后，在调参页运行世界体检，在体验页完成一局。将两份配置复制到仓库的 `studio/templates/my_world/`，把 my_world 换成你的 ID。在仓库根目录运行 `PYTHONPATH=studio python scripts/megumi_cli.py validate studio/templates/my_world`。
3. **发起 PR。** Fork [仓库](https://github.com/qy-777/megumi)，在自己的分支只提交这个目录的 scenario.yaml 和 ui.yaml，PR 描述附试玩截图、推荐滑块与预期变化。请用原创或获授权的内容，不带真人隐私、第三方素材或实验归档。说明哪些是假设，哪些是实际观察。
