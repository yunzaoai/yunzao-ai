# Yunzao Media Skill

在 Codex、Claude Code 等支持 Skill 的工具里，直接用 Yunzao 生成图片和视频。

- 无依赖：只需要系统里有 Python 3.8+，没有 MCP，没有第三方包。
- 授权简单：把 API Key 发给 AI，它会保存到本机 `~/.yunzao/config.json`，以后不用再发。
- 异步任务全自动：提交、轮询、下载，结果保存到本地。

## 一键安装提示词（复制给 Codex）

> 请帮我安装 Yunzao 图片与视频生成 Skill：
> 使用 skill-installer，从 GitHub 仓库 `lipengshi125/yunzao-skill` 的 `yunzao-ai` 目录安装（路径 `yunzao-ai`，分支 main）。
> 安装后请阅读该 Skill 的 SKILL.md，然后检查 `python` 是否可用，并引导我完成以下步骤：
> 1. 我把 Yunzao API Key 发给你，你把它保存起来（用 Skill 里的 set-key 命令）。
> 2. 用 banana-2.1 生成一张 1k 的测试图片，确认可用后告诉我可以开始创作了。

如果 skill-installer 不可用，也可以手动安装：

```bash
git clone https://github.com/lipengshi125/yunzao-skill.git
# macOS / Linux
cp -r yunzao-skill/yunzao-ai ~/.codex/skills/
# Windows PowerShell
Copy-Item -Recurse yunzao-skill\yunzao-ai $HOME\.codex\skills\
```

安装后重启 Codex 或新建任务，Skill 就会生效。

## 使用示例

- 「用 seedream-5.5 画一张 16:9 的赛博朋克夜景，2k」
- 「用 seedance-2.0 生成 5 秒视频，镜头缓慢推进，9:16」
- 「用这张图做首帧，这张图做尾帧，生成 8 秒视频：<URL1> <URL2>」

## 注意事项

1. **网络权限**：Codex 沙箱默认可能禁止联网。首次运行时请批准对 `yunzao.qzz.io` 的访问。
2. **参考图必须是公网 URL**：暂不支持直接传本地文件，需要先上传到图床。
3. **API Key 会出现在对话记录里**：这是你自己的账号和密钥，如有顾虑，可改用环境变量 `YUNZAO_API_KEY`，Skill 会优先读取。
4. **余额不足**：接口返回 402 时，AI 会提示你充值。
5. **结果文件**：默认保存在当前目录的 `yunzao_output/`。

## 目录结构

```
yunzao-ai/
├── SKILL.md              # AI 读取的使用说明
├── scripts/yunzao.py     # 提交、轮询、下载（纯标准库）
└── references/models.md  # 模型清单与参数表
```

## 更新

Skill 不会自动更新。需要更新时，把上面的「一键安装提示词」重新发给 Codex，它会用最新版覆盖旧版本。已保存的 API Key 不受影响，不用重新输入。
