# mutant-capsule

[English](README.md) · [简体中文](README.zh-CN.md)

[![CI](https://github.com/LeeJUNhao791/mutant-capsule/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/LeeJUNhao791/mutant-capsule/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/LeeJUNhao791/mutant-capsule?include_prereleases)](https://github.com/LeeJUNhao791/mutant-capsule/releases)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

保留 Python 变异测试结果背后的证据，再脱离原工作区复验。

这是一个小型 **Fang 适配器**，复用 Fang 的 diff 解析器和 AST 变异生成器。
它增加已提交源码快照、完整 stdout/stderr、pytest 导入来源与源码哈希检查，以及
按清单校验的复验；没有重新实现变异引擎，也不是 AI 代码质量认证。

![既有历史运行的15秒剪辑文字演示，不是实时录像或本轮新跑](docs/demo.gif)

复用[既有真实历史运行](docs/demo.md)：原命令耗时 **209.797 秒**，剪成 **15 秒**，
结果为 13 个 `killed`、1 个 `survived`。这不是实时录像，也不是本轮新跑。
历史演示工具版本为 0.1.0；已发布快照见
[Releases](https://github.com/LeeJUNhao791/mutant-capsule/releases)。

## 为什么做适配器

一个小型本地实验里，正确测试杀死 Fang 生成的三个变异；把测试指向未修改的外部
源码副本后，Fang 报告三个存活。本适配器将缺少目标导入视为无效，并保留来源证据。
**mutmut 已经检测缺失的变异覆盖**，这里不宣称新技术或优于 mutmut。
参见[有边界的对比](docs/comparison.md)。

## 安装

当前 alpha 版本为 `0.1.0a2`，对应标签 `v0.1.0a2`。

需要 Git、Python 3.11+、安装时的网络，以及可信的纯 Python pytest 项目。
Fang 从固定 Git revision 安装，使用 Release wheel 时也需要网络。

```sh
git clone --branch v0.1.0a2 --depth 1 https://github.com/LeeJUNhao791/mutant-capsule.git
cd mutant-capsule
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install .
# macOS/Linux: .venv/bin/python -m pip install .
```

以下命令使用该环境的解释器；先在同一环境中安装目标项目依赖。
Fang 固定为 `fdd4c5a422bffb4b9ca464976371dc3c24d8678b`；其 Python API
不是已承诺稳定的公开接口，升级前需要回归测试。
完整步骤见[五分钟安装/运行/复验指南](docs/quickstart.md)。

历史本地验证在 Windows Python 3.12.7、3.13.15 上各通过 29 项测试。
CI 配置覆盖 Linux/Windows × Python 3.11–3.13；这不等于在本地验证过所有组合。

## 对已提交变化执行变异测试

先提交源码和测试，在目标仓库根目录执行；输出必须在目标项目外，且目录尚不存在。

```sh
python -m mutant_capsule run --base HEAD~1 --output ../capsules/check-001 --timeout 5
# 限制执行数量；其余变异保留 not_run 状态。
python -m mutant_capsule run --base HEAD~1 --output ../capsules/check-002 --limit 20 --timeout 8 -- tests/test_api.py
```

默认 pytest 选择为 `tests`；在 `--` 后传递 pytest 参数。已安装 pytest 插件不会
自动加载，可用 `-- -p plugin_name tests` 显式加载。每个进程只把快照根目录与
`src` 加入其导入路径。基线与每个实际执行的变异各用一份新的源码副本，
不在输入工作区内运行 pytest。

未跟踪文件、已跟踪脏文件会被拒绝；Git 忽略文件和环境变量不会打包，
`git archive` 的 `export-ignore` 等规则仍生效。符号链接、依赖 submodule 的项目、
已跟踪字节码和非 UTF-8 Python 源码不在首版支持范围内。输出只创建，不覆盖，
已有悬空链接同样会被拒绝。

## 阅读证据

```text
check-001/
  report.json                 # 完整 HEAD/base SHA、状态、命令、退出码和耗时
  snapshot.zip                # git archive 选出的已提交输入
  mutants/<id>.py             # Fang 修改后的精确源码
  baseline.stdout.log         # 包含成功运行在内的完整输出
  baseline.stderr.log
  baseline.origin.json        # 导入路径与预期/实际源码哈希
  <id>.stdout.log
  <id>.stderr.log
  <id>.origin.json
```

报告还记录 Python/包版本、Fang 依赖 revision 和实际加载的 Fang Python 文件哈希。
`generator_revision` 是依赖固定值；`generator_files_sha256` 指纹对应实际安装文件，
不能认证被本地修改过的安装。

| 状态 | 含义 |
| --- | --- |
| `killed` | pytest 测试调用失败、会话已完成且目标来源/哈希匹配；不保证一定是断言失败。 |
| `survived` | pytest 通过，至少执行一次测试调用，且目标来源/哈希匹配。 |
| `timeout` | 超过单进程墙钟时限；来源证据可能不完整。 |
| `invalid` | 目标未导入/来源不符、会话不完整、没有实际调用，或收集/准备/运行器失败。 |
| `not_run` | 基线阻断执行，或被显式数量限制排除。 |

基线状态为 `passed`、`failed`、`invalid` 或 `timeout`。退出码 `0` 表示所选变异
全部得到明确的 killed/survived 结果；`1` 表示执行不完整，包括超时或数量限制；
`2` 表示输入、环境或证据无效。存活结果需要检查，本身不会改变退出码。
没有变异分数，超时从不计为断言杀死。

Windows 超时后的进程树终止最多等待 10 秒，再最多用 1 秒排空输出管道。
若子进程仍持有管道，`output_complete` 为 `false`，日志可能不完整。
子进程终止与临时副本清理尽力执行，不保证所有后代都被终止；报告 `cwd`
可定位仍被占用的副本。

来源检查观察 pytest 进程在收集/会话结束时导入的模块路径与源码哈希，检查每个
被变异文件，而非所有依赖。它不证明某个函数执行、断言充分或子进程导入一致；
没有对应断言的已导入目标仍可能存活。

## 复验单个结果

从 `report.json` 取变异 ID，输出放在原 capsule 外的新目录：

```sh
python -m mutant_capsule replay ../capsules/check-001 MUTANT_ID --output ../capsules/replay-001
```

复验先检查所有已记录产物哈希，再把保存的快照解到新目录，运行其基线和已保存
变异；原证据不变，原工作区后来改动不影响它。快照、payload、原始日志被修改，
或来源文件缺失，会在创建复验输出前拒绝；中断且未完成哈希清单的报告不能复验。

哈希只检测相对于清单的变化，**不是签名或认证来源**。能重写清单的人也能重写
哈希。测试以用户权限并继承环境运行；源码副本隔离不是权限隔离。依赖、OS 和
外部服务未打包，不保证跨机器复现。分享前检查已提交文件与日志中的敏感信息。

## 尝试小型夹具与开发

[快速指南](docs/quickstart.md#2-make-two-fixture-commits)给出复制
`examples/boundary`、建立两个提交、运行和复验的完整命令。
固定 Fang revision 下，弱测试预期一杀死、两存活；换成边界断言并提交，仍使用
同一个源码 base SHA，预期三个杀死。数量仅描述该夹具，不是通用质量结论。

```sh
python -m pip install .
python -m pytest tests -q
```

参见[贡献说明](CONTRIBUTING.md)、[更新记录](CHANGELOG.md)及
[Fang 第三方署名](THIRD_PARTY_NOTICES.md)。许可证为 MIT。
