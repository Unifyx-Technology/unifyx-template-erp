# Unifyx ERP 工程模板

继承 [unifyx-template](https://github.com/Unifyx-Technology/unifyx-template)，统一 ERP 项目的 Docker 构建、业务验收与交付流程。语言、框架、数据库及部署架构由项目选择。

[ERP 模块设计](erp/README.md) · [业务验收](erp/CHECKLIST.md) · [冲销示例](erp/delivery.md) · [贡献指南](CONTRIBUTING.md) · [版本记录](https://github.com/Unifyx-Technology/unifyx-template-erp/releases)

## 快速开始

选择 **Use this template** 建库。在仓库根目录用 Docker 和 Compose 插件构建并运行示例，无需在宿主机安装 Python 或启动数据库。

```sh
docker compose -f compose.yaml build
docker compose -f compose.yaml up --no-deps --exit-code-from erp-contract erp-contract
```

预期运行 9 项合成出库测试，成功后退出。根 [Dockerfile](Dockerfile) 仅构建测试工具，[.dockerignore](.dockerignore) 限定输入。[Compose](compose.yaml) 中没有预设的业务服务、端口或数据库。

[接入首个产品组件](docs/architecture.md#项目首次接入)时，为组件添加独立的 Dockerfile 和构建上下文，登记 Compose 服务与 [检查命令](unifyx.toml)。工程检查使用的 Python 与产品运行时相互独立。

## 从需求开始

在新仓库中打开 Agent，直接描述业务，例如「门店要登记预约，避免同一时段重复预订」。首次对话无需安装插件或初始化子模块。

Agent 先整理一期范围和验收场景，核对关键选择。确认后按[项目流程](docs/agents.md#需求与迭代)拆分里程碑、规划实现与验证。已有项目从[交接记录](docs/agents.md#接手已有任务)继续。

## 目录与职责

| 路径 | 维护内容 |
| --- | --- |
| [apps/](apps/README.md) | Web、移动、桌面和命令行应用 |
| [services/](services/README.md) | [ERP 组件示例](services/erp/AGENTS.md)中的[业务模块](services/erp/src/modules/README.md)、[迁移](services/erp/migrations/README.md)与[集成测试](services/erp/tests/README.md) |
| [packages/](packages/README.md) | 共享库、设计系统和接口契约 |
| [infra/](infra/README.md) | 部署定义、环境编排与运维配置 |
| [erp/](erp/README.md) | [行业约束](erp/AGENTS.md)与可执行的[出库契约](erp/tests/test_shipment.py) |
| [docs/](docs/README.md) | [需求](docs/spec.md)、[架构](docs/architecture.md)、[交付](docs/delivery.md)与只读的[公司规范](docs/unifyx-docs) |
| [plugins/unifyx-plugins/](plugins/unifyx-plugins) | 公司必选交付流程及按需查阅的上游资料 |
| [AGENTS.md](AGENTS.md) | [客户端入口](docs/agents.md)、[研发工作流](docs/agent-tools.md#unifyx-研发工作流)、[技能与权限](docs/agent-tools.md)、[任务单](examples/task.toml)与[提示示例](prompts/README.md) |
| [.agents/skills/](.agents/skills/) · [.codex/](.codex/) | [共享技能](.agents/skills/unifyx-brief/SKILL.md)、[Codex 审阅](docs/agents.md#codex-审阅)与手动检查 |
| [tools/](tools/) · [tests/](tests/) | 工程工具及其回归测试 |

## 指令速查

使用 Git 2.42+、GNU Make 和 Python 3.13 运行完整仓库检查。在[版本分支](CONTRIBUTING.md#分支与提交)上按[初始化与迁移](CONTRIBUTING.md#初始化与迁移)配置工程工具。

| 命令 | 用途 |
| --- | --- |
| `make help` 或 `make` | 离线查看全部命令及影响 |
| `make contracts` | 构建并运行隔离的出库契约，仅需 Make 和 Docker Compose |
| `make build` | 检查组件登记和 Compose 配置，构建契约与产品镜像 |
| `make setup` | 检出规范、插件目录和上游资料，准备开发环境。可能联网并暂存补建的指针 |
| `make status` | 离线查看项目阶段与下一步 |
| `make doctor` | 核对本地工程配置的一致性 |
| `make doctor-remote` | 只读联网核实 GitHub 仓库规则 |
| `make plugins-plan` | 查看本项目当前选择、资料入口和检出状态 |
| `make plugins` | [勾选参考资料](docs/agent-tools.md#unifyx-研发工作流)。偏好只保存在本地，不安装客户端插件 |
| `make map EXAMPLE=1` | 查看[订单示例](docs/architecture.md#组件依赖与变更影响)的依赖图 |
| `make impact EXAMPLE=1 FILE=packages/contracts/order.json` | 查询契约调用方。去掉 `EXAMPLE=1` 查询当前项目 |
| `make scope TASK=../task.toml BASE=起点SHA` | 按任务单和起点完整提交号检查变更范围 |
| `make check` | 执行目录检查、lint、build 和 test，包括已登记组件的命令 |
| `make release-check RECORD=仓外路径` | 复核[发布证据](docs/delivery.md)，不执行发布 |

## 模板开发人员

| 开发者 |
| --- |
| [@Pineapple274](https://github.com/Pineapple274) |
| [OpenAI Codex (@codex)](https://github.com/codex) |

[贡献指南](CONTRIBUTING.md) · [Agent 指南](docs/agents.md) · [协作署名](CONTRIBUTING.md#协作开发者) · [安全报告](SECURITY.md) · [Apache-2.0](LICENSE)
