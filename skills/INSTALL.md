# 五个 Skill 的安装与自检

请让 AI 按仓库根目录的说明安装整套流程。本页用于核对 Skill，单独装 Skill 不会收到飞书消息。

把以下六个目录作为同级目录安装到当前用户的 Codex 技能目录，默认位置为 `~/.codex/skills/`。同名目录已有本地修改时，先比较差异并备份。保留两个 vendor 目录及其许可文件。

| 目录 | 用途 |
| --- | --- |
| lalaqianchuan2 | 总控和任务交接 |
| video-transcript | 获取公开视频、转写、字幕核对 |
| lala-creative | 拆片、三版创意、选案后写分镜 |
| lala-production | 素材复用、提示词组装、剪映制作 |
| lala-review | 独立审片、问题定位和复检 |
| _lala_shared | 共用方法论、执行表字段、校验程序和可选的离线页面 |

请保留 [项目执行表字段.json](_lala_shared/assets/项目执行表字段.json)。建档、检查和验收直接使用该文件。离线手册和表单集中在 `_lala_shared/docs/`，删去网页不影响 Skill 运行。旧项目继续使用各自的 `执行记录.json` 和 `进度.md`。

## 本地配置

由安装程序生成 `_lala_shared/config.json`。路径必须展开为当前用户的绝对路径。不要把真实配置、项目文件、账号或授权上传到 GitHub。

| 键 | 内容 |
| --- | --- |
| workspace | 工作区根目录，与飞书程序共用 |
| products | 仅用于任务商品副本。源目录在工作区的 制作设置.json 中单独指定 |
| projects | 工作区内的项目目录，每条任务独立保存 |
| asrBackend | `faster` |
| asrPython | 工作区内 `.asr-faster/bin/python` 的完整路径 |
| asrModel | `Systran/faster-whisper-small` |

## 依赖和检查

macOS 需要 Python 3.11、Node.js 22 或以上、FFmpeg 和 FFprobe、curl、Chrome、uv。通用视频下载需 yt-dlp。画面文字识别需苹果 Swift 和 Vision。抖音使用独立访客会话，公开页面可能无法提供视频。不要导入其他人的登录信息。

在终端运行以下命令。第一项列出缺少的组件，须检查实际输出。第二项仅在临时目录验证建档、字幕及音轨处理。

```sh
S="$HOME/.codex/skills/_lala_shared"
python3 -B "$S/scripts/doctor.py"
python3 -B "$S/scripts/smoke.py"
```

语音识别和伴奏分离需另行下载模型及依赖。确认用户允许下载后再执行，保持 uv、Hugging Face 和 Torch 的缓存路径与日后运行账号一致。

```sh
python3 -B "$S/scripts/setup_optional.py" asr --download
python3 -B "$S/scripts/setup_optional.py" stems --download
python3 -B "$S/scripts/doctor.py"
```

安装后在新对话检查五个入口。剪映 MCP、飞书授权、回调和实际设备状态另行验证。不要发起生成任务来测试连通性。新用户未授权任何积分消耗，每次视频生成须单独确认，仅可提交一次。

## 随附依赖

- Playwright Core 1.62.1 位于 `video-transcript/vendor/playwright-core`。保留 Apache 2.0 LICENSE、NOTICE 及 ThirdPartyNotices.txt。Chrome 需用户另装。
- Python Markdown 3.11.4 位于 `_lala_shared/vendor/markdown`。BSD 三条款许可证见 `_lala_shared/vendor/markdown-3.11.4.dist-info/licenses/LICENSE.md`。

本包不含剪映、浏览器、模型权重或任何已登录账号。
