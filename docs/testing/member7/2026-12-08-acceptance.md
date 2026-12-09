# Member7 · 全链路 E2E 验收与本地回归报告

**任务：** #13 全链路验收；#14 本地回归阶段证据<br>
**报告日期：** 2026-12-08（北京时间）<br>
**测试基线：** `45786b7a2b55593b7dc4402532adf61794b1396a`<br>
**验收分支：** `member7-final-acceptance`<br>
**结论：** 本地后端回归、独立会员前端及指定核心链路通过；系统级审计和 E2E 仍有未通过项，最终 MySQL 复验尚未取得，整体为部分通过、待闭环，不是最终发布签字。

## 1. 测试范围及环境

Windows 本地、Python 3.11 项目虚拟环境、pytest/pytest-cov、FastAPI TestClient、SQLAlchemy、Vue 生产构建及 Playwright（headless Microsoft Edge）。本地浏览器和专项验收使用隔离 SQLite 与合成账号，未对现有共享数据库进行操作。会员项目使用 CI 指定的 pnpm 11.25.0。所有本轮结果均绑定以上基线及两个新增测试文件；不假设远程 main 此后未变化。

## 2. 测试结果总览

| 项目 | 实际结果 | 状态 | 证据 |
|---|---|---|---|
| 后端完整本地回归 | 552 passed / 2 skipped / 0 failed / 0 errors；341.36s | PASS（已执行项） | [JUnit](evidence/unit-tests.xml) |
| 综合覆盖率 | 90.09%，阈值 80% | PASS | [Coverage](evidence/coverage.xml)、[清单](evidence/manifest.json) |
| 七态预约专项 | 120 passed | PASS（属于后端回归中的用例） | [JUnit](evidence/reservation-tests.xml) |
| M7 新增乐观锁与 HTTP 测试 | 3 passed，已纳入 552 项 | PASS（限 SQLite / 受控错误注入） | [ORM/Service](evidence/member7-lost-update.xml)、[HTTP](evidence/member7-http.xml) |
| 系统级审计 | 45/53，8 个 false（37/43 契约检查、8/10 业务检查） | PARTIAL | [JSON](evidence/system-audit.json) |
| 基础浏览器审计 | 下单持久化、优惠券试算与核销、积分及菜单恢复 | PASS（指定场景） | [JSON](evidence/browser-audit.json) |
| 五模块核心链路 | 18/20，评价 2 项失败；自动化完整执行 | PARTIAL | [JSON](evidence/ui-results.json) |
| 独立会员前端 | 12/12 Vitest，7/7 浏览器检查，5 个构建步骤退出码均为 0 | PASS（指定场景） | [JSON](evidence/membership-results.json) |
| 真实 MySQL 50×10 并发抢座 | M4 历史 10/10 轮；当前基线未取得新执行证据 | HISTORICAL / PENDING | [M4 记录](../member4/2026-12-06.md) |
| 真实 MySQL 丢失更新专项 | 未执行 | PENDING | 待联合复验 |
| 最终合并候选全量回归、CI 与缺陷关闭 | 未确认 | PENDING | 待 M4 / 组长协调 |

本次总共收集 554 个后端测试；两个跳过项为 `test_submit_review_creates_pending_moderation` 和 `test_moderation_update`，均需独立 MySQL。行覆盖率为 2866/3106（92.27%），分支覆盖率为 406/526（77.19%）；pytest-cov 综合结果 90.09%。较原基线日志 89.9% 有所提高。覆盖率不等于业务通过率。120 项预约复跑、3 项新增专项均不能再加到 552 上；不同测试套件的检查数也不相加宣称全系统通过。

## 3. 预约并发及七态

七态：HELD、CONFIRMED、SEATED、COMPLETED、CANCELLED、EXPIRED、NO_SHOW。已有预约测试包含合法/非法转换矩阵、到期、释放桌位、版本字段等场景。120 项全部通过，不代表每种状态都经过真实浏览器操作。E2E 中实际完成 HELD → CONFIRMED（API）→ SEATED → COMPLETED，重复提交得到 HTTP 409 / 20001。

### 3.1 同桌位同一时段竞争（20001）

仓库 M4 历史记录（2026-12-06，commit `c526a6a`，job `145996322935`）记录 10 个不同日期各 50 个真实顾客 JWT，10 轮均为 1 成功、49 个 409/20001、1 条有效数据库记录（总计 500 个预约请求）。使用 TestClient 并发，隔离实例关闭同 IP 限流；不能据此推算生产吞吐。该结果明确是 M4 的历史证据，不作为 M7 在 `45786b7` 的独立实测。

最终候选复验应使用 `tests/integration/test_member4_booking_mysql.py`，每轮断言 `(wins, conflicts, active) == (1,49,1)` 且无 unexpected，并保留候选 SHA、CI 日志、各轮统计及数据库一致性证据。仅在获得授权的本地临时 MySQL/CI 中执行，不连接同学已有业务库。

### 3.2 丢失更新（20004）

M7 新增两份测试文件、三个用例：

1. `test_two_sessions_reject_lost_update`：真实 SQLite 两个独立 ORM Session 读到同一旧版本；A 更新为 SEATED、version=2；B 的旧版本提交触发 StaleDataError，最终数据库保留 A 的状态。
2. `test_service_maps_stale_version_to_20004`：受控注入 StaleDataError，验证 Service 映射 HTTP 409 / 20004。
3. `test_reservation_http_stale_version`：真实员工认证、正常更新请求及受控 Repository 冲突；校验 HTTP 409、业务码 20004、错误 envelope/request ID，最终 SEATED、version=2。

三项均通过，已纳入完整本地回归。第一项是确定性旧快照写入测试，并非 50 线程竞争；后两项为受控故障注入。真实 MySQL 下的独立事务丢失更新验证仍待补足。

## 4. 五模块实际业务链路

| 模块 | 操作及观察结果 | 结论 |
|---|---|---|
| 餐桌预约 | 主页面真实预约 HELD；重复预约 409/20001；API 确认后页面显示 CONFIRMED；员工界面进入 SEATED、COMPLETED | 指定 UI/API 流程通过 |
| 菜单、点餐与员工 | 菜单实际加载；顾客下单 $25，订单与用户及预约关联；员工 ACCEPTED → PREPARING → SERVED → COMPLETED；数据库最终状态正确 | 指定链路通过 |
| 会员与忠诚度 | 同笔 $25 订单获得 2 分；重复完成事件标记 duplicate，余额仍为 2。基础审计另外验证 25.00 的优惠券试算为 22.50、调增 10 分兑换 3 分后余 7 分 | API 通过；未证明订单实收变为 22.50 或页面选券 |
| 评分与评价 | 完成订单后提交 201/code 0；排行榜 200，但无 timestamp；未审核的 5 星评价已进入榜单（review_count=1、bayesian_score=5.0） | 部分通过，两项失败 |
| 经理分析与推荐 | API 与经理看板显示 $25.00、1 笔完成订单；系统审计另一独立订单使营收 0 → 50、订单 0 → 1 | 营收及看板指定场景通过；推荐契约待确认；未证明全部指标可用 |

主页面的顾客/经理登录由真实 API 获取 token 后写入浏览器，不能称为登录表单操作。会员积分与评价为 API 验证；推荐 UI 未验证。经理统计中 `avg_turnover=null`，`availability.table_turnover=false`，不作翻台率可用的承诺。

独立会员认证前端：注册、登录及个人资料、HttpOnly 刷新 Cookie 与无 token 命名存储键、刷新恢复、退出、管理员列表及创建员工共 7 项通过。未验证管理员改角色/启停界面、积分/等级/优惠券页面，不能把两套前端的登录表现混同。

## 5. 缺陷与验收限制

见 [缺陷记录](bugs.md)。系统审计中的六项路径差异需与接口负责人核对冻结合同；两个评价问题在 E2E 重复复现，不重复计算为新缺陷。已观察到标题文字重叠，为额外界面问题。还有源码审查发现的评价购买校验及审核权限风险，未做独立运行验证。

本轮 21 张截图文件来自真实浏览器，19 张字节不同。预约重复提交截图与成功图相同；退出图与初始登录图相同，冲突和退出的断言由 JSON/API 记录支撑，不能用这两张重复图作独立视觉证明。见 [证据索引](evidence/README.md)。

## 6. 后续联合回归与关闭条件（任务 #14）

- 确认最终候选 SHA；按同一版本重跑后端、集成/并发、前端及受影响业务链路。
- M4/M7 协作复验 50×10 MySQL、真实事务丢失更新，以及两个 MySQL 评价跳过项；记录实际结果、CI 链接/日志和数据库安全隔离。
- 对每个缺陷确认负责人、严重度、修复提交与复验结果；特别验证待审/通过/拒绝评价的公开榜单差异及统一响应格式。
- 核对阻塞级缺陷是否关闭、整体覆盖率是否达标、必需 CI 是否全绿。任务 #14 联合回归及“阻塞级 Bug 清零”目前不能签字通过。

## 7. 交付范围与证据来源

本次文档目录保存脱敏 JUnit/coverage、结构化审计结果、截图、证据哈希及复现说明。原始 ZIP 与完整日志在仓库外保存；不提交数据库凭据和本机专属信息。业务实现未由本轮修改；M4 原有实现及报告保留归属，M7 负责独立复验、补充测试与验收记录。任务 #15 的 8–12 页用户手册仍为独立交付项，当前截图可用于排版。
