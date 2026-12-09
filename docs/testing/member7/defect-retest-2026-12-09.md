# M7 缺陷复验增补 · 2026-12-09

依据 M4 当日交接摘要，与12月8日 M7 缺陷记录并列保存。注意：M4 REV-01 与 M7-REV-01 并非同一问题，不重用旧编号。以下负责人为交接中的协调方向，非已确认认领。所有 OPEN/VERIFY 均未关闭。

| M4编号 / M7关联 | 观察 | 当前状态 / 后续 |
|---|---|---|
| REV-01 / M7-RISK-01 | 未购买菜品可评价：完成仅含菜品1的订单后评价菜品2，HTTP201/code0，违反FR-REV-01 | OPEN；M9，修复后检查订单归属与购买关系 |
| REV-02 / M7-REV-02 | 待审五星评分进入公开榜单 | OPEN；M9，复验待审、通过、拒绝三态及统计 |
| REV-03 / M7-REV-01 | 榜单响应无有效timestamp | OPEN；M9/M1，复验FR-XX-01响应结构 |
| DB-01 | #226/#227/#228 Alembic 退出255；交接指出模型声明 reservations.user_id 索引，迁移缺少 ix_reservations_user_id | VERIFY；M8核对SHOW INDEX，决定迁移或模型统一 |
| DB-02 | user_coupons.created_at/updated_at 默认值 now() 与 CURRENT_TIMESTAMP 被Alembic报告差异 | VERIFY；M8/M4核对SHOW CREATE TABLE和插入默认值，尚未证明行为异常 |
| DB-03 | 初始迁移Float与模型Numeric(10,2)差异 | VERIFY；M5/M8核对真实金额列及精度；现有订单样例不足以证明所有金额准确 |
| M7-UI-01 | 原截图主系统标题重叠 | OPEN/待复验；尚无修复证据 |
| M7-API-01–06 | 历史接口存在性37/43，6项待核对 | VERIFY CONTRACT；不算6项已证业务缺陷 |
| M7-RISK-02 | 审核权限静态风险 | VERIFY；原记录未独立实测，不宣称已修复 |
| CI基础设施 | Node.js 20 弃用提示；drift非阻塞异常不影响整体绿色 | 记录并交负责人评估；不关闭检查以消除警告 |

关闭规则：填写修复 commit、实际环境、复验日期、HTTP及业务码、数据库结果、证据路径、严重度和负责人。仅实际复验通过或经正式合同确认才能关闭相应事项。阻塞级 Bug 清零未确认。
