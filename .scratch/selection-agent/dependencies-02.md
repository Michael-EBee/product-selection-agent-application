# 任务 02 依赖采用前只读核对

2026-10-18；范围为项目 `.venv`。已读取 PyPI JSON 的版本、Python 要求、依赖、许可和官方文档，之后才安装。

| 包 | 固定版本 | 许可及来源 | 判断 |
| --- | --- | --- | --- |
| openpyxl | 3.1.5 | MIT；https://pypi.org/project/openpyxl/3.1.5/ | Python >=3.8，适配 3.12；只读流式读 XLSX，不执行公式。官方警告默认 XML 防护不足，必须结合 defusedxml 和文件阈值。最近发布 2024 年，不能据版本号推定无漏洞。 |
| et-xmlfile | 2.0.0 | MIT；https://pypi.org/project/et-xmlfile/2.0.0/ | openpyxl 的纯 Python 传递依赖，用于模板写出；安装前核对元数据。 |
| defusedxml | 0.7.1 | PSFL；https://pypi.org/project/defusedxml/0.7.1/ | 无传递依赖；拒绝实体／DTD 等 XML 攻击；2021 年发布，不替代 ZIP、行数和文本限制。 |
| tzdata | 2026.5 | Apache-2.0；https://pypi.org/project/tzdata/2026.5/ | PSF 的 IANA 数据后备，Windows 本地需要；不以固定 UTC 偏移替代 Australia/Sydney。目标 Ubuntu 系统时区及补丁仍须另验。 |

官方能力依据：https://openpyxl.readthedocs.io/en/stable/optimized.html 、https://openpyxl.readthedocs.io/en/stable/ 。本次不引入 pandas，不更改全局 Python／Node，不采用任意报表自动适配。

依赖哈希由现有 pip-tools 流程记录到 requirements.lock。安装及兼容结果随 acceptance-02.md 留证；只读元数据核对不是完整安全审计。
