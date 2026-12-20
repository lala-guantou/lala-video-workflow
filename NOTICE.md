# 随包组件说明

- video-transcript 内含来自本地 article2media 引擎的视频输入、字幕清理和 Whisper 适配代码。分发版改为独立视频入口，移除文章抓取和无关语音库，并加入离线模型与目录配置。无需安装整套 article2media。
- Playwright Core 1.62.1，Microsoft，Apache-2.0。许可、NOTICE 及第三方说明位于 skills/video-transcript/vendor/playwright-core。
- 简繁转换表来自 OpenCC 的 TSCharacters 与 TSPhrases，来源说明位于 skills/video-transcript/scripts/lib/media/zh-t2s.mjs。Apache-2.0 全文见上述 LICENSE。
- Python-Markdown 3.11.4 及其许可位于 skills/_lala_shared/vendor。用于离线重建手册。
- 未打包用户素材、浏览器个人资料、账号令牌、历史案例、原作者的虚拟环境或外部模型。接收方自行配置服务并核实素材和组件授权。
Playwright Core 的内置示例 Skill 目录已从分发副本移除，避免宿主误加载。
