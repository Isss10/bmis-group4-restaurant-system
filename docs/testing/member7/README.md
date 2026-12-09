# Member7 验收资料索引

基线：`45786b7`（本地验收分支 `member7-final-acceptance`）。本目录为 2026-12-08 阶段性交付材料，不表示最终合并版本已通过全部验收。

- [任务 #13 / #14 阶段性验收报告](2026-12-08-acceptance.md)
- [缺陷与待确认事项](bugs.md)
- [证据说明及复现步骤](evidence/README.md)
- [证据清单、校验摘要及来源 ZIP 哈希](evidence/manifest.json)

新增的三个专项测试在 `tests/unit/test_member7_lost_update.py` 和 `tests/unit/test_member7_lost_update_http.py`，不在此文档目录重复存放。

M4 历史 MySQL 证据见 [2026-12-06 M4 验收记录](../member4/2026-12-06.md)。最终候选 SHA 的真实 MySQL 复验、缺陷闭环和联合回归仍待完成。原始 ZIP 与完整日志保存在仓库外；不提交真实数据库凭据、`.env`、机器专属路径或虚拟环境。
