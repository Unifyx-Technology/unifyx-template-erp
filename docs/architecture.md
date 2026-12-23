# 架构与接入

按[公司仓库结构](unifyx-docs/工程规范/仓库结构.md)选择首个组件。用下表记录项目决策，按[场景验收](unifyx-docs/工程规范/场景验收.md)选取验证方法，结果写入[交付记录](delivery.md)。

## 项目设计

| 关注点 | 项目记录 |
| --- | --- |
| 关键路径 | [验收编号 → 入口 → 契约 → 组件 → 数据或外部服务] |
| 边界 | [维护方、公开接口、数据归属、权限及事务范围] |
| 运行条件 | [工具链、依赖版本、配置示例、启动和测试命令] |
| 失败与恢复 | [异常行为、重试边界、降级、停止条件和恢复验证] |
| 重要取舍 | [方案、依据和复核条件](references.md) |

## 项目首次接入

按业务事实、事务边界及交付方式选择架构。一个服务可以包含多个模块，也可以把应用、服务和共享包分开构建。`services/erp/` 提供可选的目录示例。单体、分布式部署和具体语言均由项目决定。

### Docker 构建

1. 在 `apps/`、`services/`、`packages/` 或 `infra/` 下建立组件。组件内遵循框架惯例，维护源码、测试、锁文件、`Dockerfile` 和 `.dockerignore`。选择适用的构建工具和运行镜像，限制构建上下文，排除凭据、环境文件、数据库和缓存。
2. 在根 [compose.yaml](../compose.yaml) 的 `services` 中为组件登记构建目标。保留独立的 `erp-contract`。下例把订单服务的构建上下文指向组件目录。
3. 在 [unifyx.toml](../unifyx.toml) 启用项目模式并登记同名目标。每条命令在组件目录执行。构建命令显式指定根 Compose 文件，最后一个参数选择服务。示例的 lint 使用 Dockerfile 的同名阶段，test 调用组件自有的容器测试与报告导出命令，接入时替换为实际检查。

```yaml
# compose.yaml 中的增量
services:
  orders:
    build:
      context: ./services/orders
```

```toml
mode = "project"
profile = "erp"
owner = "@org/orders-team"
register = "Lark 项目台账条目标识"

[[component]]
path = "services/orders"
depends_on = []
report = "build/junit.xml"
risks = ["write"]
lint = ["docker", "build", "--target", "lint", "."]
build = ["docker", "compose", "-f", "../../compose.yaml", "build", "orders"]
test = ["make", "test"]
```

Compose 服务可仅用于生成静态文件、共享包或其他构建制品。构建目标与常驻进程分别设计。跨组件输入按需使用 [additional_contexts](https://docs.docker.com/reference/compose-file/build/#additional_contexts)，在注册表同步登记依赖。共享包无需监听端口。

### 验证与交付

- 快速验证用 `docker compose -f compose.yaml build`。单独运行 `make contracts` 核对[出库示例](../erp/README.md#运行与接入)。根镜像只包含参考实现及合成测试，运行时使用非特权用户、只读文件系统且禁用网络。
- 完整工程检查先运行 `make setup`，再用 `make check` 检查登记、配置并调用各组件命令。单条组件命令限时 600 秒。各组件按[语言规范](unifyx-docs/编码规范)验证格式、实际构建和回归测试，确保无测试或检查失败时返回非零退出码。
- 对照[任务单](../examples/task.toml)复核依赖、镜像来源、写入范围、运行权限与回退方式。真实数据库事务、并发、身份与审批使用隔离产品环境验证。按验收编号记录交付证据并更新 [Agent 入口](../AGENTS.md)。

[结构检查](../tools/layout.py)要求保留公共入口。`docs/` 接受 Markdown、图表、常用图片和 PDF，`examples/` 接受 Markdown、TOML、JSON 和 YAML，`prompts/` 只放 Markdown。规范子模块单独维护。

为每个组件登记测试报告路径，追加一份[本期交付登记](../examples/delivery.toml)。按[验收与交接](delivery.md)替换示例中的组件、用例和确认依据，执行 `make doctor`。

按[风险表](../erp/README.md#erp-风险与自动验收)声明组件的 `risks` 并补齐自动验收项的 `checks`。测试命令须将本次容器运行生成的 JUnit XML 导出到宿主组件目录。避免将缓存镜像构建或根目录合成示例作为产品测试。

## 组件依赖与变更影响

在 [unifyx.toml](../unifyx.toml) 的 `[[component]]` 用 `depends_on` 列出直接依赖的组件路径。明确没有仓内依赖时写 `depends_on = []`。省略该字段表示尚未核实。CI 拒绝指向未知组件、自身或重复目标的声明。

下面是[合成示例](../examples/impact.toml)。箭头从调用方指向依赖。管理端调用订单服务，订单服务依赖订单契约。修改契约时沿箭头反向核对两个调用方。

```mermaid
flowchart LR
    c0["apps/console"] --> c1["services/orders"] --> c2["packages/contracts"]
```

在仓库根目录执行以下命令即可复现。去掉 `EXAMPLE=1` 查询当前项目。

```sh
make map EXAMPLE=1
make impact EXAMPLE=1 FILE=packages/contracts/order.json
```

| 返回字段 | 本例结果与用途 |
| --- | --- |
| `direct` | 直接修改 `packages/contracts`，先验证契约兼容性 |
| `dependents` | 复查 `services/orders` 的输入校验及 `apps/console` 的失败提示 |
| `unmapped`、`undeclared` | 分别列出未归入组件的路径和未声明依赖的组件。本例均为空 |
| `full_review` | 本例为 `false`。组件未登记、变更无法归属或声明不完整时，按全项目复核 |

开发前记录起点提交。开发后在根目录用 `make impact BASE="$BASE"` 查询本次差异，`BASE` 填任务开始时的完整提交号。单文件查询可用 `make impact FILE=相对路径`。两种查询均不执行组件命令。

图来自声明，无法自动发现动态路由、共享表、消息订阅或仓外调用。对照源码、接口清单和目标环境复核，依赖变化与代码一同提交。影响分析用于确定优先复测的路径，所有变更仍须核对授权范围并运行 `make check`。

## 继承与维护

通用模板提供组件登记、分支与 PR 检查。本模板增加 Docker 构建与 ERP 行业约束。工程工具配置集中在 [tools/](../tools/)，静态检查只覆盖工具和参考测试。实际组件按登记命令检查。更新通用模板时按[继承和升级](../CONTRIBUTING.md#继承和升级)核对增量和业务入口。
