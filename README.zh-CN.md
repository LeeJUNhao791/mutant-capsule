# mutant-capsule

[English](README.md) · [简体中文](README.zh-CN.md)

[![CI](https://github.com/LeeJUNhao791/mutant-capsule/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/LeeJUNhao791/mutant-capsule/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/LeeJUNhao791/mutant-capsule?include_prereleases)](https://github.com/LeeJUNhao791/mutant-capsule/releases)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

保留 Python 变异测试结果背后的证据，然后在脱离原工作区的情况下
复验该结果。

`mutant-capsule` 是一个小型 **Fang 适配器**，复用 Fang 现有的 diff 解析器和
AST 变异生成器。它增加了已提交源码快照、完整的 stdout 与 stderr、
校验 pytest 是否从预期源码副本导入每个目标文件，以及基于哈希校验的
复验机制；它不会重新实现另一套变异引擎。

![既有历史变异运行的 15 秒剪辑文字演示，并非实时录像或本轮新跑](docs/demo.gif)

此演示复用[既有历史运行](docs/demo.md)：从一次实际耗时 **209.797 秒**的
命令中剪辑出 **15 秒**，结果为 13 个 `killed` 与 1 个 `survived` 变异。
它不是实时录像，也不是本轮新跑。历史演示对应的工具版本为 0.1.0；
已发布快照列表见 [Releases](https://github.com/LeeJUNhao791/mutant-capsule/releases)。

## 为什么做适配器？

在一个小型本地实验中，充分的测试杀死了 Fang 生成的三个变异。
当同一组测试被重定向到未修改的外部源码副本时，Fang 报告了三个
存活变异。本适配器将缺失目标导入视为无效，并保留相关证据。
**mutmut 已经检测缺失的变异覆盖**；此处不宣称提出了新的
变异测试技术，也不宣称优于 mutmut。
参见[有边界的对比](docs/comparison.md)。

## 安装

Alpha 预览版：**0.1.0a2**，发布标签 `v0.1.0a2`。可先阅读
[五分钟安装/运行/复验指南](docs/quickstart.md)，或查看
[剪辑版真实历史演示及其证据边界](docs/demo.md)。

需要 Git、Python 3.11+、安装阶段的网络访问，以及可信的纯 Python
pytest 项目。Fang 从其固定的 Git revision 安装，安装 Release wheel
时亦是如此。原始预览版的本地验证在 Windows Python 3.12.7 与
3.13.15 上各通过 29 项测试。CI 覆盖 Windows 与 Linux 上的
Python 3.11–3.13；Linux 与 Python 3.11 尚未在本地测试过，
不等同于已做过本地全组合验证。

```sh
git clone --branch v0.1.0a2 --depth 1 https://github.com/LeeJUNhao791/mutant-capsule.git
cd mutant-capsule
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install .
# macOS/Linux: .venv/bin/python -m pip install .
```

下文命令均使用该虚拟环境的解释器。请先在同一环境中安装目标项目依赖。
Fang 固定在源码修订版 `fdd4c5a422bffb4b9ca464976371dc3c24d8678b`。
其 Python API 并非声明稳定的公开集成接口；
更新此固定版本必须通过回归测试验证。

## 对已提交差异执行变异测试

请先提交源码与测试，然后在目标仓库根目录运行，并将输出目录置于
目标仓库**外部**：

```sh
python -m mutant_capsule run --base HEAD~1 --output ../capsules/check-001 --timeout 5
# 可选：限制执行数量；其余变异记为 not_run。
python -m mutant_capsule run --base HEAD~1 --output ../capsules/check-002 --limit 20 --timeout 8 -- tests/test_api.py
```

默认的 pytest 选择路径为 `tests`。在 `--` 之后传入额外的 pytest 参数。
已安装的 pytest 插件不会自动加载；如需启用，请使用 `-- -p plugin_name tests`。
每个进程启动时仅把快照根目录与 `src` 加入其导入路径。

基线在其独立的快照副本中运行。每个实际执行的变异都会获得一份全新
副本。两个步骤均不会在输入工作区内运行 pytest。输出目录仅允许新建，
已有悬空链接同样会被拒绝。未跟踪的输入文件与已跟踪脏文件会被拒绝；
Git 忽略文件与环境变量不会被打包。`git archive` 的 `export-ignore` 等
规则仍会生效。符号链接、依赖 submodule 的项目、已跟踪字节码以及
非 UTF-8 Python 源码均超出本 MVP 支持的输入范围，
执行前请确认目标仓库满足上述前提。

## 阅读证据

```text
check-001/
  report.json                 # 完整 HEAD/base SHA、状态、命令、退出码与耗时
  snapshot.zip                # git archive 选出的已提交跟踪输入
  mutants/<id>.py             # 每次 Fang 编辑后的精确源码
  baseline.stdout.log         # 完整进程输出（包括成功运行）
  baseline.stderr.log
  baseline.origin.json        # 导入的目标路径与预期/实际源码哈希
  <id>.stdout.log
  <id>.stderr.log
  <id>.origin.json
```

`report.json` 还会记录 Python/依赖包版本、Fang 的依赖修订版，以及
已安装 Fang Python 文件的哈希。`generator_revision` 是依赖固定值；
`generator_files_sha256` 对实际从已安装包加载的代码计算指纹。
它不能用于认证被本地修改过的安装环境。

| 状态 | 含义 |
|---|---|
| `killed` | pytest 测试调用失败、会话正常结束，且目标来源/哈希匹配。 |
| `survived` | pytest 通过、至少执行过一次测试调用，且目标来源/哈希已验证。 |
| `timeout` | 超过配置的单个进程墙钟时限。来源证据可能不完整。 |
| `invalid` | 缺少或错误的目标导入、会话未完成、未执行任何测试调用，或收集/准备/运行器失败。 |
| `not_run` | 基线阻断了后续执行，或被显式数量限制排除。 |

超时发生后，Windows 进程树终止最多等待 10 秒，随后最多用 1 秒排空
输出管道。如果子进程仍持有管道，`output_complete` 为 `false`，日志
可能不完整。子进程终止与临时副本清理均尽力执行；如果子进程仍保持
副本打开，可通过记录的 `cwd` 定位该副本。
不保证每一个后代进程都已被停止。

基线状态为 `passed`、`failed`、`invalid` 或 `timeout`。退出码 `0` 表示
所选变异全部获得明确的 killed/survived 结论；`1` 表示执行不完整（含
超时或数量限制）；`2` 表示输入、环境准备或证据无效。存活结果属于
需要人工检查的发现，本身不会改变退出码。
本工具不计算变异分数，且超时从不计为断言杀死。

来源检查在收集与会话完成时观察 pytest 进程实际导入的模块路径及源码
哈希。它检查每个被变异的源码文件，而非所有依赖。它**不能**证明某个
特定函数已被执行、失败一定源于断言，或者子进程也导入了同一文件。
已导入但缺乏对应断言的目标代码仍然可能存活，
因此仍需结合原始测试日志审查。

## 复验单个结果

从 `report.json` 获取变异 ID，然后在原 capsule 外指定一个新的输出目录：

```sh
python -m mutant_capsule replay ../capsules/check-001 MUTANT_ID --output ../capsules/replay-001
```

复验会校验所有已记录产物的哈希，将保存的快照解压到全新目录，重新
运行其基线和已保存的变异，并保持原证据完好无损。原工作区的后续
改动不会影响复验。快照、payload、原始日志被改动，或来源文件缺失，
均会在创建复验输出前被拒绝。
中断且未完成哈希清单的报告无法复验。

这些哈希只检测相对于清单的变化，**并非签名或经认证的溯源证明**。
能够改写清单的人同样可以改写其哈希。测试是可信代码，会以你的用户
权限和继承的环境运行；这只是源码副本隔离，而非安全沙箱。测试日志与
已提交文件可能包含敏感数据：分享 capsule 前请先检查。依赖项、操作
系统与外部服务不会被打包。复验会记录环境差异，
但不保证在另一台机器上复现相同结果，
请勿将其当作跨机可重复构建承诺。

## 尝试小型夹具

在本仓库根目录下，将示例复制到新的同级目录：

```sh
python -c "import shutil; shutil.copytree('examples/boundary', '../capsule-demo')"
cd ../capsule-demo
git init -b demo
git add .
git commit -m "before boundary change"
python -c "from pathlib import Path; p=Path('demo/__init__.py'); p.write_text(p.read_text().replace('age > 18', 'age >= 18'))"
git add .
git commit -m "include boundary"
python -m mutant_capsule run --base HEAD~1 --output ../capsules/demo-weak --timeout 5
```

上述弱测试仅检查返回值类型：在固定 Fang 修订版下，预期得到 1 个杀死
与 2 个存活。将其测试替换为以下内容并提交，然后针对**同一个源码基准
提交**（用其 SHA 代替 `HEAD~1`）再次运行：

```python
from demo import eligible

def test_boundary():
    assert eligible(17) is False
    assert eligible(18) is True
```

预期得到 3 个杀死。上述数量仅针对该夹具与当前固定修订版。

## 开发

```sh
python -m pip install .
python -m pytest tests -q
```

参见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [CHANGELOG.md](CHANGELOG.md)。采用 MIT 许可证；
Fang 第三方署名保留在 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
