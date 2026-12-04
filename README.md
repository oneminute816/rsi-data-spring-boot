# rsi-data-spring-boot

基于 `ymxiong/rsi-skill-spring-boot` 的完整 Spring Boot 多模块项目。`FLOW_RUN` 接收前端画布结构，由 JVM 内的 Apache POI Skill 处理 SpreadsheetBench 原版工作簿，返回三组输入的修复前后对照。**从 [CASES.md](CASES.md) 进入十题逐项复核**：每题都有前端画布 JSON、后端请求 JSON、三组结果、页面截图和原因。方法与局限见 [BENCH_REPORT.md](BENCH_REPORT.md)。

## 环境与依赖

| 组件 | 已使用版本 |
| --- | --- |
| JDK / Maven | Zulu JDK 8u514 / Maven 3.9.11 |
| Spring Boot / Apache POI | 2.1.9.RELEASE / 4.1.2 |
| MySQL / Eureka | Docker MySQL 8.0.36 / `ymxiong/spring-center` `7818d683929d` |
| 后端基线 / Flow 基座 | `ymxiong/rsi-skill-spring-boot` `ff6db08d5ace` / `ymxiong/rsi-flow` `93cc223de5bc` |

私有 Maven 构件需要项目方提供的 `settings.xml`。该文件可能含凭据，必须留在本机。[bench/dataset](bench/dataset) 包含从 [SpreadsheetBench 官方 v0.1 原版数据](https://github.com/RUCKBReasoning/SpreadsheetBench) 选出的十条 `dataset.json` 记录和对应的 60 个原版工作簿；其他 902 题不在仓库内。原始完整 `dataset.json` 的 SHA-256 是 `E5137ECBEC4273D91344A0C8FEB2AFF2D4A93D5881AC40E490250DFD8DB227DE`，工作簿文件直接从原包复制，没有改写。十题评分默认使用仓库内子集。

## Windows PowerShell 启动

使用 PowerShell 7。将本仓库、`spring-center` 和 `rsi-flow` 放在同一父目录，先克隆依赖，再替换本机路径并依次构建：

```powershell
$root = 'E:\大规模skills'
Set-Location $root
git clone https://github.com/oneminute816/rsi-data-spring-boot.git
git clone https://github.com/ymxiong/spring-center.git
git clone -b dev_rsi https://github.com/ymxiong/rsi-flow.git
git -C "$root\spring-center" checkout 7818d683929d3e7e1c193bdeb33a17a8e89080af
git -C "$root\rsi-flow" checkout 93cc223de5bc8f0510801796a46a8ae391725be9
$mvn = "$root\tools\apache-maven-3.9.11\bin\mvn.cmd"
$settings = "$root\settings.xml"
$env:JAVA_HOME = 'C:\Program Files\Zulu\zulu8.98.0.201-ca-jdk8.0.514-win_x64'
$java = Join-Path $env:JAVA_HOME 'bin\java.exe'
& $java -version
& $mvn -s $settings -f "$root\rsi-flow\pom.xml" -DskipTests install
& $mvn -s $settings -f "$root\spring-center\pom.xml" -pl center-starter -am -DskipTests package
& $mvn -s $settings -f "$root\rsi-data-spring-boot\pom.xml" -pl core-starter -am -DskipTests package
```

上述命令假定 Maven、JDK 8 与私服 `settings.xml` 位于示例路径；使用自己机器上的实际路径即可。两处 `checkout` 固定了本次验证使用的上游依赖提交。若只验证 `/api/bench/health` 与十题 `FLOW_RUN`，不需要运行原项目其他数据库业务接口。

新机器先用 Docker 创建 MySQL 8.0.36 和空库；已有 `rsi-data-mysql` 容器时，执行 `docker start rsi-data-mysql` 并跳过下面的 `docker run`。十题运行使用工作簿文件；若要运行原项目的其他数据库业务接口，仍需项目方提供对应 schema/初始化数据。密码只在当前终端输入，不写进仓库：

```powershell
$root = 'E:\大规模skills'
$java = 'C:\Program Files\Zulu\zulu8.98.0.201-ca-jdk8.0.514-win_x64\bin\java.exe'
$dbPassword = Read-Host 'Local MySQL password' -MaskInput
docker run -d --name rsi-data-mysql -p 127.0.0.1:43477:3306 -e MYSQL_ROOT_PASSWORD=$dbPassword -e MYSQL_DATABASE=skillTesting-coredev-db mysql:8.0.36
$mysqlReady = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    docker exec rsi-data-mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqladmin ping -uroot --silent' *> $null
    if ($LASTEXITCODE -eq 0) { $mysqlReady = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $mysqlReady) { throw 'MySQL did not become ready on port 43477' }
$env:SPRING_DATASOURCE_PASSWORD = $dbPassword
Set-Location "$root\rsi-data-spring-boot"
Start-Process -FilePath $java -ArgumentList @('-jar', "$root\spring-center\center-starter\target\center-starter-1.0.0-executable.jar", '--spring.profiles.active=dev') -WindowStyle Hidden
& $java -jar .\core-starter\target\core-starter-1.0.0-executable.jar --spring.profiles.active=dev
```

最后一条命令保持运行；另开终端确认：

```powershell
Invoke-RestMethod http://127.0.0.1:10096/eureka/apps
Invoke-RestMethod http://127.0.0.1:33477/api/bench/health
Invoke-RestMethod http://127.0.0.1:33477/api/bench/tasks
```

`/api/bench/tasks` 返回带 `case_number` 的十题。前端首页自动载入相应的 `public/cases/caseN.json`；点击“运行三例”经现有 facade 调用 Spring Boot `FLOW_RUN`。前端 `pnpm dev` 和后端都启动后，在**本后端仓库目录**运行：

```powershell
./scripts/collect-jvm.ps1
./scripts/unload-jvm.ps1 -BaseUrl http://127.0.0.1:33477
```

第一条命令从前端 HTTP 静态路径读取十份画布、核对本仓库 `bench/cases/caseN.json`，再通过前端代理向后端 POST 固定请求；默认输出 `local-results/cases/result1.json` 至 `result10.json`，期望十题各 3/3。第二条命令验证错误候选 0/3、停用后 3/3、误删必需节点被拒及回滚后 3/3。运行会创建工作簿副本，不覆盖原版数据。提交的本次固定案例结果在 [evidence/cases](evidence/cases)。

数据库 URL、用户名、Eureka 地址与数据路径分别由 `SPRING_DATASOURCE_URL`、`SPRING_DATASOURCE_USERNAME`、`EUREKA_URL`、`BENCH_DATASET_ROOT` 覆盖；输出目录由 `BENCH_OUTPUT_ROOT` 覆盖。默认端口为 MySQL `43477`、Eureka `10096`、后端 `33477`。`local-results/`、`.env*` 与 `settings.xml` 不提交。

## 本机验证结果

在 JDK 8、Maven 3.9.11、MySQL 8.0.36 和 Eureka `10096` 下，`core-starter` 多模块打包成功，应用在 `33477` 启动；`/api/bench/health` 与 `/api/bench/tasks` 返回 200。目标 MySQL 库没有业务表，十题仍由 JVM `FLOW_RUN` 各运行三组。固定请求经前端代理执行，修复前 **0/30**、修复后 **30/30**；浏览器逐题点击也得到十次 HTTP 200 和十次 3/3 页面反馈，见 [逐题证据](CASES.md)。`unload-jvm.ps1` 的错误候选、停用、拒绝误删及回滚检查通过。这验证了本次十题路径；原项目其他数据库接口未在空库中验证。

## 实现与 SDD 审查

`FlowCodeRun.flowCodeRun` 仍对应原流程 JSON 的 `FLOW_CODE_RUN`，输入 `structure`、输出字符串 `result`，未改流程契约，因此无需同步平台侧 JSON。`SpreadsheetBenchRunner` 校验画布节点与依赖链、读取三组原版输入、调用 `SpreadsheetSkills`，只在评分时读取参考答案。`FlowEngineService` 的 `finally` 保证异常时释放引擎；`BenchCatalogController` 只提供题目清单和健康检查。

所给后端 SDD 以“业务默认只补 FlowCode”为原则。本项目为支持原工程没有的工作簿执行能力，新增了 `core-flow` 辅助类与 POI 依赖，以及只读查询接口；没有修改生成的流程 JSON、模型、DAO 或业务数据库接口。`FLOW_RUN` 的非 SpreadsheetBench 输入保留原有行为。Java Skill 是本项目的十题定制实现，不代表通用 SpreadsheetBench 求解器；评分仅检查指定答案区域的值，公式和样式不在本轮验收范围内。

## 本周：人工结构影响的 LLM 编排

继续使用上面的十题数据、前端画布和 JVM `FLOW_RUN`。`scripts/llm-orchestrate.py` 让 `deepseek/deepseek-flash` 从十个原子操作和一个已知错误候选中选出三节点顺序，再把模型选择变成平台画布，经前端开发代理送到 Spring Boot 执行。模型只看到题目描述、类型和 Skill 能力清单；答案工作簿、`answer_position` 和 `task.skill` 不作为单题答案提供。人工干预条件沿用上周的输入检查与输出检查顺序，并排除 `17-35` 中已失败的 `text-date-only` 候选；中间操作仍由模型选择。无干预条件也要求三个节点及两个检查节点，但不锁定顺序。两种条件使用相同十题、模型、温度 `0`、`max_tokens=250`，每题各调用一次。

运行前先启动本 README 的 MySQL、Eureka、Spring Boot 和前端 README 的 `pnpm dev`。在本仓库目录执行：

```powershell
& ..\research\.venv\Scripts\python.exe scripts\llm-orchestrate.py --plan
& ..\research\.venv\Scripts\python.exe scripts\llm-orchestrate.py --execute --publish-views --output local-results\llm-week
python scripts\llm-orchestrate.py --replay --output local-results\llm-replay
```

`--execute` 会向模型服务发出 20 次付费请求，需要研究组 `research-llm` 已安装在该 Python 环境，且本机 `research/.env` 或环境变量提供 `THINGO_UNI_API_KEY`、`RESEARCH_PROJECT_ID`、`RESEARCH_USER_ID`；每次调用写入研究组本机用量账本，不提交密钥、原始回复或账本。新机器可以用 `--env-file` 和 `--ledger` 指向自己的本地文件。`--replay` 只用 Python 标准库和已发布画布，不调用模型；老师没有模型密钥也可重跑十题。脚本写工作簿副本到忽略目录，不修改原版输入。

本次固定运行的 [模型决策与状态](evidence/llm/summary.json) 显示：人工结构条件 **10/10 题、30/30 组通过**；无人工结构条件 **7/10 题通过**。无人工结构的 case1、case8 模型正文为空，case6 的 JSON 截断，均标为结构无效，没有替模型补齐或记作评分零分；其余可执行请求的 [逐题 Spring Boot 报告](evidence/llm) 保留修复前后评分与执行节点。[重放摘要](evidence/llm/replay-summary.json) 再次得到十题各 3/3。前端 `public/generated/case1.json` 至 `case10.json` 是这次通过后发布的模型画布，页面可点击“载入 LLM 编排”再运行。一次调用和十道挑选题不足以证明人工约束稳定提高模型成功率。

### 递归修订与结构检索

同一脚本的 `--evolve` 从上周 `17-35` 的失败链 `validate-input → text-date-only → filter-date-rows → validate-output` 出发。按所给视频后半段的“示例结构、可用 Skill、模型生成 JSON、执行后继续修订”流程，使用同类型检索中的 case9 作**格式示例**（相似度仅 `0.07`，不视作可复用操作），把错误节点及原因交给模型。模型输出含 `elements` 和 `links` 的新拓扑；适配层校验后补齐平台画布字段，交给现有 Spring Boot `FLOW_RUN` 执行。视频直接向 FlowEngine 注册新 flow；本项目的 `FLOW_RUN` 已接受画布结构，因此复用这个入口。模型最多修订两次；候选须满足人工固定的检查顺序、排除已失败节点、保持三组输入 SHA-256 一致，并且三组全部通过、严格通过数高于旧结构才被接受，否则重跑并恢复已发布画布。本次一次修订就删去 `text-date-only`，结果由执行失败 **0/3** 变成 **3/3**；[模型拓扑与修订决策](evidence/llm/evolution-case7.json)、[失败报告](evidence/llm/evolution-seed-case7.json)和[修订后报告](evidence/llm/evolution-revised-case7.json)可分别核对。模型只收到失败 Skill 和错误原因，没有收到答案格的期望值。这是一次受限的失败反馈进化演示，不是大规模进化搜索。

`scripts/scan-structures.py` 在本机官方原版 912 条指令上，用词项 TF-IDF 余弦相似度检索同任务类型的十份人工结构，并检查每题三组工作簿是否齐全；完整逐题检索结果留在忽略目录，只公开[全量汇总](evidence/llm/full-dataset-scan.json)。扫描覆盖 **912/912** 条，当前 Java Skill 仅支持十个已实现的题号，另外 **902** 条只得到检索候选、**没有执行或评分**。官方包中有 **7** 题缺少规范的三组文件名或组数。未支持题的最高相似度也只到 `0.3436`，因此不能把相似结构直接当作可运行 Skill；新增题需先实现并验证操作，再扩展后端题目目录。完整工作簿仍只在本机，不上传公开仓库。

复核可选的 912 题检索时，从[官方仓库](https://github.com/RUCKBReasoning/SpreadsheetBench)取得 `data/spreadsheetbench_912_v0.1.tar.gz`，放在本仓库根目录。压缩包解出的顶层目录应是 `all_data_912_v0.1`；该目录只保存在 Git 忽略的 `local-results/` 内。随后在本仓库运行：

```powershell
New-Item -ItemType Directory -Force local-results/full-dataset | Out-Null
tar -xf ./spreadsheetbench_912_v0.1.tar.gz -C local-results/full-dataset
python scripts/scan-structures.py --plan
python scripts/scan-structures.py --execute
python scripts/llm-orchestrate.py --evolve-plan
& ..\research\.venv\Scripts\python.exe scripts\llm-orchestrate.py --evolve --output local-results\llm-evolution
```

全量扫描不调用模型；`--evolve` 最多再发两次付费调用，仍使用研究组用量账本。当前方法可迁移的部分是“相同类型先检索结构、模型据失败节点修订、三组严格评分选优、退步回滚”；不能仅凭这十份专用 Skill 宣称解决全部 SpreadsheetBench 题。
