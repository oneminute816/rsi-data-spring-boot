# 十个固定案例：结构、运行与原因

十题选自 SpreadsheetBench 原版 v0.1。编号 `case1` 至 `case10` 固定对应 [bench/tasks.json](bench/tasks.json) 中的 `case_number`。每题有三个原版输入工作簿和三个仅供评分的参考答案工作簿，位于 `bench/dataset/spreadsheet/<题号>/`；其余 902 题没有上传。原始输入只读，Java Skill 将处理结果写入被 Git 忽略的 `local-results/`。三个样例全部通过才记该题通过。

**四类交付物**：前端 `public/cases/caseN.json` 是可视化库 `setView()` 加载的画布结构；后端 `bench/cases/caseN.json` 是可直接 POST 到 Spring Boot `/api/engine/flow` 的 `FLOW_RUN` 请求，`params.structure` 包含同一画布；`evidence/cases/resultN.json` 是 Spring Boot 返回的三组运行报告；本文件逐题解释选择、失败和结果。`evidence/cases/ui-caseN.png` 记录在提供的前端页面实际点击运行后的状态。

画布均采用 `validate-input → 题目专用 Skill → validate-output` 的有向链。输入检查验证所需工作表及源数据，专用 Skill 对输入副本实施确定性转换，输出检查确认目标区域生成。参考答案只进入评分函数，不进入 Skill 操作。十份固定结构按已确定的节点与顺序生成；页面仍允许人工调整、保存和导出。脚本先从前端静态路径下载案例 JSON，核对与后端请求体一致，再经前端开发代理把请求发给 Spring Boot。**这些结构只针对所选三组样例，不代表自动发现了对全部 SpreadsheetBench 题有效的通用 Skill。**

| 案例与原题 | 前端画布 | 后端请求 | 运行结果 | 前端截图 | 三组修复前差异数 → 修复后 |
| --- | --- | --- | --- | --- | --- |
| 1 · `12307` | [case1.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case1.json) | [case1.json](bench/cases/case1.json) | [result1.json](evidence/cases/result1.json) | [页面](evidence/cases/ui-case1.png) | `2/2/2 → 0/0/0` |
| 2 · `15829` | [case2.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case2.json) | [case2.json](bench/cases/case2.json) | [result2.json](evidence/cases/result2.json) | [页面](evidence/cases/ui-case2.png) | `1/1/1 → 0/0/0` |
| 3 · `34033` | [case3.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case3.json) | [case3.json](bench/cases/case3.json) | [result3.json](evidence/cases/result3.json) | [页面](evidence/cases/ui-case3.png) | `2/2/2 → 0/0/0` |
| 4 · `38823` | [case4.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case4.json) | [case4.json](bench/cases/case4.json) | [result4.json](evidence/cases/result4.json) | [页面](evidence/cases/ui-case4.png) | `2/2/2 → 0/0/0` |
| 5 · `40478` | [case5.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case5.json) | [case5.json](bench/cases/case5.json) | [result5.json](evidence/cases/result5.json) | [页面](evidence/cases/ui-case5.png) | `1/1/1 → 0/0/0` |
| 6 · `21-16` | [case6.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case6.json) | [case6.json](bench/cases/case6.json) | [result6.json](evidence/cases/result6.json) | [页面](evidence/cases/ui-case6.png) | `9/10/3 → 0/0/0` |
| 7 · `17-35` | [case7.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case7.json) | [case7.json](bench/cases/case7.json) | [result7.json](evidence/cases/result7.json) | [页面](evidence/cases/ui-case7.png) | `1445/1445/1375 → 0/0/0` |
| 8 · `19-7` | [case8.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case8.json) | [case8.json](bench/cases/case8.json) | [result8.json](evidence/cases/result8.json) | [页面](evidence/cases/ui-case8.png) | `缺 MINUS 表 ×3 → 0/0/0` |
| 9 · `22-47` | [case9.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case9.json) | [case9.json](bench/cases/case9.json) | [result9.json](evidence/cases/result9.json) | [页面](evidence/cases/ui-case9.png) | `18/18/18 → 0/0/0` |
| 10 · `23-24` | [case10.json](https://github.com/oneminute816/rsi-data-platform/blob/main/public/cases/case10.json) | [case10.json](bench/cases/case10.json) | [result10.json](evidence/cases/result10.json) | [页面](evidence/cases/ui-case10.png) | `3713/3713/3713 → 0/0/0` |

## 逐题原因

1. **`12307` 条件计数**：输入的 A2:A10 是允许的国家，B11:H11 是国家列，各公司行给出人数。修复前 `I12:I13` 为空，不能得到答案中的 `I12=2`。选择 `count-positive-countries`，只统计名单内且人数为正的国家列；三组输出目标格都匹配答案。
2. **`15829` 区间查表**：`B1` 是用量，`B2` 是套餐，F:I 给出套餐、用量下界和上界、月费。修复前 `B3` 为空。`tariff-range-lookup` 同时匹配套餐与闭区间，再写入费用；第一组 `B3=500`，三组均匹配。
3. **`34033` 最近日期查找**：H:J 给出项目、参数和查询日期，A:E 保存历史记录。原输入 `K9:K10` 缺值。`lookup-latest-dated-item` 只在同一项目且日期不晚于查询日的记录中选最近日期，再按参数列取值；第一组 `K9=301`，三组目标区域匹配。
4. **`38823` 日期与文本求和**：E4:F4 限定日期，H4:H7 是文本关键词，A:C 是记录。原输入 `I6:I7` 未求和。`sum-date-text-match` 仅累加日期在范围内且文本含关键词的数值；第一组 `I6=9`，三组匹配。
5. **`40478` 标记间文本提取**：A1:A3 的文本含两个空格和 ` - ` 分隔符，原输入 `B3` 为空。`extract-between-markers` 取第二个空格之后、分隔符之前的内容；第一组 `B3=Camera Server`，三组匹配。
6. **`21-16` 重复键转置**：`Orig Data` 的 A/B 列分别是键和值，`FinalReport` 应按相同键横向排列值。原输入的目标区分别有 9、10、3 格不匹配。`transpose-duplicate-groups` 按键聚合并保持来源顺序写入 `FinalReport`；三组均无差异。
7. **`17-35` 日期筛选**：`FILTER 5b!I2:J2` 是 Excel 日期界限，A:E 是待筛记录，I:M 是输出。原目标区分别缺 1445、1445、1375 格。错误候选 `text-date-only` 要求文本日期，三组都在该节点失败；停用它并保留 `filter-date-rows` 后，按日期区间复制匹配行，三组通过。失败、停用与回滚另见 [unload.json](evidence/unload.json)。
8. **`19-7` 正负拆表**：原输入只有 `LASTROW`，缺少答案要求的 `MINUS` 和 `PLUS` 工作表。`split-positive-negative` 计算余额，按正负写入新表并生成汇总行。评分器对该题汇总公式显式重算；三组目标区域均匹配。这里的修复前是“缺表”，不能写成数值零差异。
9. **`22-47` 排序去重**：`sheet1` 的 B:C 是待处理组合，J 列给出名称优先序，原输出 G:H 为空，三组各有 18 格不匹配。`priority-sort-deduplicate` 按 B:C 组合去重并按优先序排序；第一组 `G2=HASSAN`，三组匹配。
10. **`23-24` 匹配删除**：A:E 是数据行，I 列是待删除的 A 列值清单。原输入首格是 `ATALAYAS`，答案首格应为 `BACALAOS`，三组各有 3713 格差异。`delete-matching-rows` 过滤命中行、保留其余 A:E 的顺序并上移；三组匹配。

## 复核边界

在 JDK 8 / Spring Boot 2.1.9 / Apache POI 4.1.2 和 Node 24 / Next.js 16 的本机环境中，十个固定后端请求经前端代理全部返回 3/3；浏览器又逐题切换并点击“运行三例”，十次 `FLOW_RUN` HTTP 请求均为 200，页面均显示 3/3。完整复现命令见两个仓库的 README。评分只比较原题 `answer_position` 的值，按两位小数规范化；不声称验证格式、目标区域外副作用或其余 902 题。
