PYTHON ?= python3
PY = .venv/bin/python
RUFF = .venv/bin/ruff
CATALOG = $(PYTHON) -B plugins/unifyx-plugins/tools/catalog.py
export PYTHONDONTWRITEBYTECODE := 1
export PYTHONUTF8 := 1

.PHONY: help setup deps check lint build contracts test docs-init docs-latest docs-pinned sync follow-docs scope forms map impact
.PHONY: modules-init plugins-init plugins-latest plugins-pinned
.PHONY: status doctor doctor-remote release-check
.PHONY: plugins plugins-list plugins-plan plugins-check plugins-restore plugins-fetch
help: ## 离线查看本页。直接运行 make 也只显示帮助
	@awk -F ':.*## ' 'BEGIN { print "Unifyx 命令速查（仓库根目录）" } \
		/^[a-z][a-z-]*:.*## / { printf "  make %-13s %s\n", $$1, $$2 } \
		END { print "执行检查前请先审阅组件命令。这些命令可能写入文件或联网。" }' Makefile

setup: modules-init ## 检出规范、目录和上游资料，再准备 .venv，可能联网并暂存补建的指针
	$(MAKE) plugins-fetch
	$(MAKE) deps
	@echo 'Ready. Use make check. Optional: make follow-docs.'

deps: ## 创建或更新 .venv，安装依赖时可能联网
	$(PYTHON) -m venv .venv
	$(PY) -m pip install --disable-pip-version-check -r tools/requirements-dev.txt

status: ## 离线查看立项入口、版本与验收清单，无需初始化
	$(PYTHON) -B -m tools.project status

doctor: ## 离线核对本地准备、登记与依赖，不运行产品命令
	$(PYTHON) -B -m tools.project doctor
	$(PY) -B -m tools.quality doctor
	$(MAKE) plugins-check

doctor-remote: ## 使用 GitHub CLI 只读检查默认分支规则，需联网
	$(PYTHON) -B -m tools.protection

release-check: ## RECORD=仓外记录 复验产品并核对当前提交的交付证据
	@test -n "$$RECORD" || { echo 'make release-check RECORD=../release.toml'; exit 2; }
	$(MAKE) doctor
	$(PYTHON) -B -m tools.project release-check --record "$$RECORD"
	$(MAKE) check
	$(PYTHON) -B -m tools.project release-check --record "$$RECORD"

modules-init: ## 仅检出两个一级子模块，可能联网并暂存补建的指针
	$(PYTHON) tools/standards.py init

docs-init: ## 检出锁定的规范版本，可能联网并暂存补建的指针
	$(PYTHON) tools/standards.py init --module docs

docs-latest: ## 联网获取规范主线，能快进时更新子模块工作区
	$(PYTHON) tools/standards.py latest --module docs

docs-pinned: ## 将规范工作区恢复到索引锁定的版本，可能联网
	$(PYTHON) tools/standards.py pinned --module docs

plugins-init: ## 检出锁定的插件目录，可能联网并暂存补建的指针
	$(PYTHON) tools/standards.py init --module plugins

plugins-latest: ## 联网预览插件目录主线
	$(PYTHON) tools/standards.py latest --module plugins

plugins-pinned: ## 将插件目录恢复到索引锁定的版本，可能联网
	$(PYTHON) tools/standards.py pinned --module plugins

plugins: ## 勾选 Agent 参考资料，写入本地 Git 元数据。非交互模式只显示计划
	$(CATALOG) select --project .

plugins-list: ## 列出团队审核的插件目录
	$(CATALOG) list --project .

plugins-plan: ## 查看当前项目实际选用的资料与入口
	$(CATALOG) plan --project .

plugins-check: ## 离线核对团队配置与来源指针
	$(CATALOG) check --project .

plugins-restore: ## 重置本地选择，恢复团队配置
	$(CATALOG) restore --project .

plugins-fetch: ## 按目录锁定的提交检出上游资料，可能联网
	$(CATALOG) fetch --project .

sync: ## 联网快进当前跟踪分支，再预览规范和插件主线
	UNIFYX_SYNC=1 git -c submodule.recurse=false pull --ff-only
	$(PYTHON) tools/standards.py latest

follow-docs: ## 写入本地 Git 配置，启用钩子和 git sync 别名
	$(PYTHON) tools/follow.py

forms: ## 用当前规范覆盖两份 Issue 模板和一份 PR 模板
	$(PYTHON) tools/forms.py --write

check: lint build test ## 执行全部 lint、build、test 检查

lint: ## 核对格式、静态规则、表单与组件登记
	$(PYTHON) tools/standards.py verify
	$(RUFF) format --check --config tools/pyproject.toml tools tests erp/tests
	$(RUFF) check --config tools/pyproject.toml tools tests erp/tests
	$(PY) -m tools.quality lint
	$(MAKE) plugins-check

build: ## 校验 Compose，构建工程契约镜像及已登记的产品镜像，可能联网
	docker compose -f compose.yaml config --quiet
	$(PY) -m compileall -q -f tools tests
	$(PY) -m tools.quality build
	docker compose -f compose.yaml build erp-contract

contracts: ## 用 Docker 构建并运行合成契约，首次构建可能联网
	docker compose -f compose.yaml up --build --no-deps --exit-code-from erp-contract erp-contract

test: ## 运行模板、行业及已登记组件的测试
	$(PY) -m unittest discover -s tests -v
	$(PY) -m tools.quality test

scope: ## TASK=../task.toml BASE=起点40位SHA  按仓库外任务单核对改动范围
	@test -n "$$TASK" && test -n "$$BASE" || { echo 'make scope TASK=/path/task.toml BASE=<sha>'; exit 2; }
	@set -- --task "$$TASK" --base "$$BASE"; \
	if [ "$$PARTIAL" = 1 ]; then set -- "$$@" --partial; fi; \
	$(PY) tools/scope.py "$$@"

map: ## 只读输出 Mermaid 组件依赖图，加 EXAMPLE=1 查看示例
impact: ## BASE=起点40位SHA 或 FILE=相对路径  输出 JSON 影响清单，可加 EXAMPLE=1
map impact:
	@set -- $@; \
	case "$$EXAMPLE" in 1) set -- "$$@" --example ;; ""|0) ;; *) echo 'Use EXAMPLE=1' >&2; exit 2 ;; esac; \
	if [ "$@" = impact ]; then \
		if [ -n "$$FILE" ]; then set -- "$$@" "--path=$$FILE"; fi; \
		if [ -n "$$BASE" ]; then set -- "$$@" "--base=$$BASE"; fi; \
	fi; \
	"$(PY)" -B -m tools.impact "$$@"
