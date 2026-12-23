# 贡献指南

## 从任务到合并

1. 通过 Issue 记录问题、用户目标和可观察的验收条件。跨仓任务注明联调版本。公开记录仅保留可披露的内容，内部需求和技术决策保留在 Lark。
2. 从最新主线创建或切换到目标版本分支。把 [task.toml](examples/task.toml) 复制到仓库外，记录起点提交和允许修改的路径。使用 [Agent 指南](docs/agents.md)选择适用的规则和验证入口。
3. 运行定向验证、范围核对和全量检查。推送分支，通过三项检查后发起 PR。将同一份脱敏任务单放入正文唯一的 `toml` 代码块。列出版本、实际结果、未覆盖项、AI 参与和必要的回退步骤。
4. PR 检查从目标分支读取范围检查器。评审者对照原始任务核验完整差异，尤其检查新增依赖、授权、流水线和数据迁移。项目的业务验收与发布授权另行确认。

## 分支与提交

一个版本使用一个 `X.Y.Z` 分支和一个 PR。提交首行和 PR 标题统一为 `vX.Y.Z-动作：简述`，例如 `v1.0.1-fix：拒绝重复订单号`。标签、预发布、动作和版本递增遵循[公司命名规范](docs/unifyx-docs/CONTRIBUTING.md#分支与提交)。依赖更新也随版本分支交付。

## 合并权限

禁止直接向 `main`、`master` 提交或推送。仅仓库负责人可通过 PR 合入主干。合并前同步主线，解决评审讨论，核对 `PR / lint`、`PR / build`、`PR / test`。使用合并提交保留祖先。主线通过检查后按[合并与发布规则](docs/unifyx-docs/CONTRIBUTING.md#合并权限)创建带注释的标签和 Release。

命名校验复用 [公司规范检查器](docs/unifyx-docs/tools/naming.py)。CI 在 lint 中检查新提交、分支、PR 标题或标签。运行 `make follow-docs` 后，本机也会在提交和推送前检查。首次克隆的工作区仍需单独启用钩子。

## 业务项目升级

在版本分支同步工程工具、检查、项目指令与两个子模块指针。保留现有业务代码和负责人登记，按[版本登记](docs/delivery.md#版本登记)增加报告及验收映射。先运行 `make status`、`make doctor`，再验证真实组件。获准联网后用 `make doctor-remote` 核对 GitHub 默认分支的 PR、三项检查、严格同步、讨论解决与更新限制。逐一核实负责人及规则例外。该命令只读，不修改仓库设置。

## 范围复核

项目模式默认核对本期完整任务单。多人并行时可在本地用 `make scope PARTIAL=1 TASK=../task.toml BASE="$BASE"` 核对同一汇总 Issue 下相互对应的 REQ 和 AC 子集。PR 仍核对完整版本和实际变更范围，并检查本库 Issue 处于打开状态。路径声明由负责人对照批准范围复核。

```sh
# 在版本分支动手前记录起点，跨会话保存完整 SHA
BASE=$(git rev-parse HEAD)
# 根据 Issue 填写仓库外的任务单后再修改代码
make scope BASE="$BASE" TASK=../task.toml
make check
git diff --stat "$BASE"
git status --short
```

`allowed_paths` 只接受精确相对文件和以斜杠结尾的目录。范围检查包含提交净差异、暂存、未暂存和未忽略的新文件，重命名检查两端。`docs/unifyx-docs` 和 `plugins/unifyx-plugins` 分别按一个路径核对，其他项目文档逐文件核对。任务书里的命令仅供审查，不由检查器执行。检查不追踪已撤销的中间修改、不审查读操作或全部秘密，不能替代隔离环境和人工核权。依赖更新须纳入版本分支并通过三项 CI 和评审。

## 初始化与迁移

业务项目使用公司组织私有库。GitHub 模板生成独立快照，分支保护和审批规则需在新仓库配置。首次在版本分支运行 `make setup`，依次检出规范与插件目录、目录锁定的上游资料，再准备开发环境。若快照缺失一级子模块指针，工具按 `.gitmodules` 中各自的 `bootstrap` 恢复并暂存。用 `git diff --cached --submodule=log` 核对后提交。

### 接入 Agent 资料目录

版本分支同步 `Makefile`、结构检查器、测试、项目指令和插件目录指针。保留 [unifyx.toml](unifyx.toml) 的 `[plugins]` 表与 `base`、`engineering` 组合，项目扩展在同一表的 `include` 中登记。运行 `make plugins-check` 离线核对团队配置，按[选用指南](docs/agent-tools.md#unifyx-研发工作流)检查实际入口。回退时一并恢复模板配置、工具和指针。

### 从 2.x 升级到 3.x

1. 准备 Docker 引擎和 Compose 插件。核对 `docker compose version`，在版本分支合并根构建文件、检查工具和 CI。Python 3.13 仅用于工程维护与参考示例，版本、依赖和 Ruff 配置移入 `tools/`。同步更新已有脚本的引用。
2. 保留项目已有语言、框架和目录。在根 Compose 文件中合并 `erp-contract` 与产品构建服务，逐个核对 [Dockerfile、构建上下文与注册命令](docs/architecture.md#项目首次接入)。确认无人依赖旧入口后再切换构建流程。
3. 运行 `make setup`、`make contracts` 与 `make check`，逐项核对业务镜像和测试。旧项目按需迁移。若构建或验证失败，恢复上一版构建配置、注册表、工具及工作流，复测后再发布。

### 升级 Agent 配置

将[工具与权限指南](docs/agent-tools.md)和根指令、Agent 指南、两端导读技能一同迁移，核对四处相对引用。合并项目定制内容时，保留 Claude 导读的手动触发字段 `disable-model-invocation: true` 和审阅代理的只读工具集合。额外权限、钩子和个人设置不得混入这些入口。将组件内的 Claude 规则按路径归入根 `.claude/rules/`。

在版本分支同步检查器、测试与 `tools/requirements-dev.txt`，用 `make deps` 安装固定版本依赖。保留项目已有技能，按[共享技能与配置规范](<docs/unifyx-docs/工程规范/Agent 协作.md#接入与迁移>)逐项合并根目录配置，检查同名技能和相对路径。通用模板的 Codex 文件和导读元数据在项目模式下可按需选用。

运行 `make check`。CI 会读取配置并核验字段、资源和权限。另行审查脚本、命令与数据访问范围，在目标客户端按[验证步骤](docs/agents.md#客户端与验证)检查加载结果。升级失败时恢复原配置、检查器和配套依赖。

### 从 1.x 迁移到 2.0

1. 从当前稳定提交创建版本分支，按[仓库结构](docs/unifyx-docs/工程规范/仓库结构.md)补齐四个公共目录及说明。把业务组件归入对应目录，例如将 `backend/` 迁至 `services/api/`，保留框架内部结构。模板不会自动移动项目文件。
2. 按[接入说明](docs/architecture.md#项目首次接入)同步组件路径、依赖、检查命令、锁文件和 CI 工作目录。更新调用方、部署脚本、任务单与局部 Agent 指令。先确认依赖仓库根工作区的工具可在组件内运行。
3. 在同一分支核对规范指针和表单。运行 `make map`、范围检查和 `make check`，验证组件命令确实执行。失败时回到升级前的项目版本及其规范指针，对照原模板版本逐项排查。

### 迁移旧版子模块

早期版本将整个 `docs` 当作子模块。升级前确认项目和子模块的本地修改、分支、未跟踪文件均已妥善保存。推荐在新目录克隆新版、执行 `make setup`，再逐项迁入项目文档，保留旧目录供比对。不要把原子模块的 Git 元数据复制进新目录。旧版迁移需要同时修改 Git 路径、上游地址、CI 和范围规则。遇到旧检出或本地修改时，同步工具会停下。

## 规范更新

规范与插件目录分别锁定到已验证的提交。下表只操作一级子模块。操作前保护本地改动。工具会预检所选子模块，遇到来源异常、未保存的变更或额外文件时停止。

| 操作 | 两个子模块 | 仅规范 | 仅插件 |
| --- | --- | --- | --- |
| 初始化 | `make modules-init` | `make docs-init` | `make plugins-init` |
| 预览上游主线 | `python3 tools/standards.py latest` | `make docs-latest` | `make plugins-latest` |
| 恢复索引版本 | `python3 tools/standards.py pinned` | `make docs-pinned` | `make plugins-pinned` |

更新或恢复插件目录后，审阅来源与提交，再用 `make plugins-fetch` 获取其中锁定的二级子模块 `sources/cursor-plugins`。用 `make plugins-plan` 查看实际入口。上游版本由插件库统一维护，项目只提交一级指针。

`make sync` 先快进当前跟踪分支，再预览两个上游。预览不暂存或提交。审阅 `.githooks/` 后可用 `make follow-docs` 启用本库的 `git sync`、合并后刷新和提交、推送前检查。普通 `git pull` 未发生合并或快进时不会触发钩子。保留已有配置，停用时只撤销本工具新增的 `core.hooksPath` 和 `alias.sync`。

### 采纳上游更新

1. 在版本分支运行预览，用 `git diff --submodule=log` 检查提交、许可证与兼容性。Dependabot 的建议也按版本 PR 采纳。
2. 按[子模块操作](docs/unifyx-docs/工程规范/仓库结构.md#子模块操作)同步指针与 `bootstrap`。例如，采纳已核验的插件更新时执行下列命令。
3. 规范表单有变更时运行 `make forms`，核对生成的两份 Issue 表单和一份 PR 模板。运行 `make check`，核对暂存差异后提交。CI 校验两个指针及初始化版本的一致性。

```sh
git config -f .gitmodules submodule.plugins.bootstrap "$(git -C plugins/unifyx-plugins rev-parse HEAD)"
git add .gitmodules plugins/unifyx-plugins
git diff --cached --submodule=log
```

## 继承和升级

按[四库职责与更新](docs/unifyx-docs/工程规范/仓库结构.md#继承与更新)分别核对规范、模板和插件版本。插件库管理来源、目录和自研内容。模板维护[项目选用规则](docs/agent-tools.md#unifyx-研发工作流)与检查入口。个人选择不随仓库提交。

`unifyx-template-erp` 保留 `unifyx-template` 的 Git 祖先。在干净的 ERP 版本分支上核对通用模板的增量。如果新增提交的版本与目标分支一致，可用 `git merge --no-ff --no-commit FETCH_HEAD` 检查差异。跨版本移植时按目标版本重新提交所需变更。保留 ERP 配置，重建表单并运行全套检查。无共同祖先时停止。不要强行合并无关历史。

```sh
git fetch git@github.com:Unifyx-Technology/unifyx-template.git main
git merge-base HEAD FETCH_HEAD
# 确认共同祖先和待合入变更后再合并
```

项目创建时记录来源仓库、模板提交号和 `git submodule status` 中的两个提交。通用框架升级随目标版本的 PR 提交，按差异移植，不自动覆盖项目改动。

## 协作开发者

[Unifyx Technology](https://github.com/Unifyx-Technology) 维护本模板。[开发人员名单](README.md#模板开发人员)列出负责人和 AI 协作开发者。从模板创建新项目时，按实际贡献更新项目名单，保留原模板来源。

按实际贡献记录作者。共同开发时，在提交正文末尾空一行，按[共同作者格式](https://docs.github.com/en/pull-requests/how-tos/commit-changes/creating-a-commit-with-multiple-authors)为每位共同作者各写一行。主作者无需重复署名。Codex 作为共同作者时使用以下尾注。

```text
Co-authored-by: Codex <noreply@openai.com>
```

PR 说明各自完成的工作。合并时核对最终提交的署名，避免遗漏或重复。署名只记录贡献，不授予访问、审批或合并权限。
