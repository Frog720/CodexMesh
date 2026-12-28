# CodexMesh

[English](README.md) · [下载](https://github.com/Frog720/CodexMesh/releases) · [安全说明](SECURITY.md)

把任务交给另一台电脑上已打开的 Codex 会话，自己继续工作，稍后按编号收取回信。项目包含一个 Python 命令行工具和一个可选的 Codex Skill。

## 为什么做这个工具

我在 Mac 上给 Windows 发了一道测试题。对方已经答完，发送命令却还在等唤醒确认，最终报告超时。如果这时重发一次，对方可能做两遍。

CodexMesh 把发送和收信分开。即使唤醒结果未知，只要收到符合条件的回信，仍能读到结果。提交后立即返回的是本地任务编号，模型回答仍需要时间。

## 第一次使用

1. 两端安装 [Open Cross Session](https://github.com/leeguooooo/open-cross-session/releases/tag/v0.9.57) 和 Codex。按[配对文档](https://github.com/leeguooooo/open-cross-session/blob/v0.9.57/docs/lan.md)核对双方验证码。仅与可信设备配对，对方能向可达会话发消息。用 `ocs who --lan` 确认目标会话在线。
2. 发送端准备 Python 3.9 或更新版本。在虚拟环境中打开仓库目录，执行 `python -m pip install .`，也可以直接安装发布页提供的 wheel。接收端无需额外安装 CodexMesh。
3. 在发起任务的 Codex 会话里运行下列命令。把 desk 换成对端给本机使用的名称，把示例目标换成实时列表里的地址。

```sh
codexmesh init --name desk
codexmesh doctor
ocs who --lan
echo '请检查失败的测试，只报告原因。' | codexmesh send review-001 codex-12345678@studio
codexmesh status review-001
codexmesh wait review-001 --seconds 30
```

Windows PowerShell 通过管道发送中文前可运行 `$OutputEncoding = [Text.UTF8Encoding]::new($false)`。正文上限 6000 字符。省略任务编号时会自动生成。

可选执行 `codexmesh install-skill`。它会在用户目录的 `.agents/skills/codexmesh` 安装 Skill，已有同名文件时停止。确保 Codex 能在 PATH 找到命令，然后在新会话里说“让另一台电脑的 Codex 复核测试，收到结果后告诉我”。

## 怎样判断是否成功

- `submitted_locally` 表示本地已启动发送进程。远端是否存储和唤醒要看 `delivery.stored` 与 `delivery.wake`。
- `reply` 表示发件地址、收件身份、编号和时间匹配。还要看正文，对方可能只报告了阻碍。
- `pending` 表示尚未找到回信。后台自动查看 90 秒，之后仍可在原会话用 status 或 wait 查询。
- 遇到 `check_failed`、超时或状态未知时，用 `ocs inbox` 和 `ocs read 频道名 --peek` 核查。其他客户端提前读信可能影响自动发现，已知本地频道时可在发送时指定 `--channel`。保持两端时钟同步。

同一状态目录下的相同编号只能提交一次。换编号会创建新任务。双方文件和聊天记录保持独立，使用的模型和执行权限由各自 Codex 决定。

## 版本范围

v0.1.0 为预发布版。已验证 macOS 发送、Windows 接收，使用 OCS 0.9.57。自动化测试使用模拟对端，其他设备组合仍需实机验证。任务元数据默认保存在 `~/.codexmesh`，消息正文由 OCS 管理。卸载用 `python -m pip uninstall codexmesh`，另行移除自行安装的 Skill，OCS 配对关系不变。

本项目由 Frog720 独立维护，使用 [MIT 许可证](LICENSE)。OCS 为独立依赖。
