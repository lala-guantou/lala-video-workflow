# 参与改进

欢迎提交可复现的问题和小范围修改。请注明 macOS、Python、Codex 和剪映版本，写清发生在哪张卡、期望结果与实际结果。示例只用虚构数据。请勿上传账号、聊天原文、私有链接、真实产品资料、配置、日志或客户成片。

提交前在源码根目录运行 `python3.11 -B install.py test`。已装音乐依赖时，再运行 `python3.11 -B -m unittest discover -s skills/_lala_shared/tests -p test_music.py`。修改方法论或专项入口后运行 `python3.11 -B skills/_lala_shared/scripts/handbook.py` 重建手册。分发包由 `python3.11 -B tools/package.py` 从干净源码生成。

涉及费用、素材使用或对外写入的改动，需要覆盖未授权、参数变化和重复提交的情形。不要在自动测试里调用真实账号或生成接口。贡献的自有代码按仓库 MIT 许可分发，第三方许可请随原文件保留。
