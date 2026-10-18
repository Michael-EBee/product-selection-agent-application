# 任务 04 本地实现与验证记录

Status: passed-local

- 日期：2026-10-18。
- 执行依据：用户在 03 完成后要求“继续”，承接已批准计划中的 04 本地模拟实现、验证、预检和提交。
- 干净起点：`1028bcf0263e286e862bdca0c3b6d0b35db97392`；认领提交 `48631d8`。
- 固定实现候选：`0d8df8605d9c08e1a1084dfe5a20587df0845a25`。
- 结论：任务 04 本地实现通过，为实现者验证及两轴只读预检；不是项目独立验收、完整 PRD、真实来源、预测效果或目标机验收。
- 规则：[recommendations-v2](../../docs/product-recommendations.md)；演示：[两类模拟输入](../../templates/recommendations-demo/README.md)；预检：[preflight-04.md](preflight-04.md)。

## 固定对象与全新环境

Windows PowerShell，Python 3.12.2、SQLite 3.43.1 回滚日志、Node 24.19.0、npm 11.17.0。无新增依赖或数据库迁移，仍为 Alembic 0003；输入合同仍兼容 selection-input-v1／v2，新分析规则另赋 recommendations-v2，旧完成结果不改写。

| 候选文件 | Git blob |
| --- | --- |
| requirements.lock | `c04d536cbe5b1e845965f4bb1f8406571ff9c54a` |
| frontend/package-lock.json | `569e4825897c3874343bbaa9dfcbe4cfef7b333e` |
| openapi.json | `9ed7e47994ddf47a4ad0ea92f202da9da501a7c2` |
| frontend/src/api-schema.d.ts | `3872507a6c173cbdd0e1289d5d48cc2c8150a83f` |
| templates/recommendations-demo/simulated.xlsx | `dbc0387f15b65edf5c35fdd29ef7323d2a70f6c4` |

两类模拟 XLSX 原件 SHA-256：`071b435621352290b106081f9a11035ace759683b6bc96fac9c5688e89a65a9c`。XLSX／CSV 原件字节各自留存，按规范业务值比较等价性，不要求跨格式文件哈希相同。

用 git archive 固定候选，Expand-Archive 解压到原先不存在的 `runtime/clean04-0d8df86`；重新创建 .venv／node_modules，没有复制开发环境、dist 或数据库。Python 按原哈希锁及 only-binary 安装；npm ci 使用项目内 task02 下载缓存，offline／ignore-scripts／no-audit，重新校验完整性。浏览器复用项目 runtime/ms-playwright，未更新依赖或全局配置。

| 检查 | 结果 |
| --- | --- |
| Python 哈希锁安装／npm ci | 成功；129 个前端包；没有新漏洞审计结论 |
| python -m pytest -s | **81 passed**，111.66 秒；原 57 项＋本卡 24 项 |
| export-openapi --check／pip check | 通过；No broken requirements found |
| npm run api:check／typecheck／build | 通过；JS 1,089.51kB／gzip 347.72kB |
| npm run test:e2e | **6 passed**，28.7 秒；模拟数据库、真实 Web／worker 和 Chromium |
| 原 0003 模拟库兼容 | 已完成旧分析原值／指纹／数据库 JSON 不变；旧排队规则明确失败 RULE_UNAVAILABLE，结果 409；新建 recommendations-v2 可完成，指纹与旧规则不同 |

保留 TestClient 弃用、NO_COLOR 及 Vite 单包告警；pytest-socket 对测试网地址的阻止提示为预期保护。浏览器只放行回环 8011。全部检查仅在本机模拟环境，未调用模型或目标机。

## 业务证据

| 范围 | 实际结果 |
| --- | --- |
| 同次两类 | HTTP 创建一个含已有／新候选的任务，各类型独立名次；新候选 `4 × 0.5 = 2`，起点计划即时可售的算例 7／30 天销量 14／60，30 天利润 510.00，各类型首项名次均为 1 |
| 显式假设 | 缺系数暂缓且日需求未知；显式 0 得零需求，销量零而仓储仍为 −30.00；负数、NaN、Infinity、空值请求 422。模拟系数能在其他字段声明 actual 的隔离算例中单独传递模拟标记 |
| 滚动周 | PRD 30 日 60、最近周 28、前周 7，差 21、变化 300%；日需求仍 2，未来 7 天需求 14。前周零不计算百分比；缺日不补零，保留已记录件数和缺失日期 |
| 期间独立性 | 早期 partial 来源／早期非法销量导致 30 日不足，但完整最近两周仍可显示；近期重叠坏行使对应周不完整，保留问题记录，不让有效副本遮蔽冲突 |
| 来源时区／DST | D=10-16 Sydney 时，New York 截止时刻 10-15 09:00−04:00、完整 30 日 09-15～10-14；仍进行中的 10-15 大额记录不进入基线。Sydney 10-04／10-05 起点分别转换 New York 前日 10:00／09:00，实际日期边界通过 |
| 库存与晚到 | 原仓可售起点为零；未知可售时间不计供应，明确第 8 天可售时 7 天销量零、利润 −7.00 且暂缓，30 天销量 46。快照／计划及原仓／在途／FBA 保留显示 |
| 来源范围 | 跨市场相同商品标识不误并；已有商品指定海外来源仍 HISTORY_SCOPE，不自动切换；混选不同卖家来源也暂缓，周参考不冒充完整 |
| 原币与费用 | 非 AUD 缺汇率来源等字段保留 FX_REQUIRED、原值／币种和文件定位，利润未知且无名次，已知销量仍保留；不补模拟汇率或费用 |
| 筛选与分页 | 42 SKU 含两类各 21，类型筛选发生在分页前，两页分别 20＋1、名次各 1–21。缺标题保留 SKU，非法合并类型 422 |
| 两格式演示 | 通过鉴权模板接口实际下载 XLSX／CSV 后上传，固定业务指纹一致；已有商品 58／492.00，新候选两窗 0／−7.00、46／384.00 |
| React 与双语 | 系数初始空白；来源可逐 SKU 选择；语言切换保留日期、系数、标题原文、版本、类型、窗口及数字；纽约实际期间、原仓和 7 天暂缓可见。前端不计算业务数值或重排 |

两格式演示业务指纹：`aab6ec7afa961f8480eb0837a9266832543cea0a7e4af1324bc048386bcdc9e3`。既有 100 SKU／9,000 销量／1,000 库存／800 费用固定负载回归仍完整发布，CSV／XLSX 指纹均为 `8e43c97e2d1da61304c274359e9fd2eb8cdb7c5b6e3549c80f7ba1c7d2983915`；分析提交至全量读完约 2.600／2.528 秒，不含导入，也不是目标机性能结论。

## 预检、复现与限制

Standards 零可行动项；Spec 发现 1 项 P2 期间独立性缺口，经两种失败回归及重叠坏行回归修复后复核零剩余。两轴分开保留在预检记录。开发时浏览器曾因重复隐藏选项和类型选择定位失败，修正交互定位后通过，未跳过测试。

本机截图：[新候选 7 天详情](../../runtime/clean04-0d8df86/runtime/screenshots/task04-new-listing.png)。全套 Python 输出在忽略的 runtime/clean04-0d8df86/runtime-python-checks.txt。旧库兼容用 task03 固定归档创建的模拟库，只读备份原数据库并复制模拟私有原件到本次 runtime/legacy-check 后验证；原库未被修改，未读取真实业务资料。

本卡覆盖 AC07–AC09、AC14 及相关 AC04–AC06 的本地部分；来源核验及团队决定仍属 05，完整队列／分批／恢复属 06。未验证真实跨市场系数、Amazon／ERP 映射、税费／汇率、预测效果、实际 glm-4.7-flash、Ubuntu／补丁、阿里云上海 2 核 2GB、HTTPS、资源／OOM／并发及备份恢复；没有服务器操作或真实数据外发。最终目标仍为该服务器上的浏览器应用。

最终证据提交只更新本记录、任务和计划；应用、锁及测试仍对应固定候选。
