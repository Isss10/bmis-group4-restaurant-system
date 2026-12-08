# Member7 · Bug 跟踪记录与待确认事项

日期：2026-12-08；基线 `45786b7`。优先级依据仓库 [Bug 跟踪模板](../../bug_record_template.md)（P0 致命 / P1 严重 / P2 一般 / P3 轻微）。以下优先级为 M7 建议、待负责人确认；负责人列为建议协调方向，尚无认领或修复承诺。

## A. 已复现的业务及 UI 问题

| ID | 问题 | 建议优先级 | 复现步骤 / 预期 | 实际 / 证据 | 状态 / 建议协调 |
|---|---|---|---|---|---|
| M7-REV-01 | 排行榜缺少统一 timestamp | P2 | 顾客完成订单后提交评价，再 GET `/api/v1/reviews/dishes/ranking`；应返回统一 envelope 的 timestamp | HTTP 200 但 timestamp 缺失；[system](evidence/system-audit.json)、[E2E](evidence/ui-results.json) | OPEN / 评价负责人 |
| M7-REV-02 | 未审核评价影响公开排名 | P1（待确认阻塞级） | 全新菜品的完成订单提交 5 星评价，审核前读取公开榜单；待审评价不应进入统计 | HTTP 201 提交后榜单已包含该菜品，review_count=1、bayesian_score=5.0；两份审计均复现 | OPEN / 评价负责人 |
| M7-UI-01 | 主系统标题两行文字重叠 | P3 | 打开主菜单/预约/员工页面，在采集时的 1440×960 视口观察标题 | 标题重叠；[菜单截图](evidence/screenshots/ui/01_menu.png) | OPEN / 主前端负责人 |

REV-01/02 是系统审计的两个业务失败项，在 E2E 中重复复现，并非另外两项新缺陷。UI-01 为截图观察，不属于上述 53 项或 20 项自动化检查的失败计数。

## B. 六项接口契约差异（待核对，而非已确认运行失败）

系统审计使用历史契约检查路由存在性。以下六个 false 只说明当前 OpenAPI 未满足该检查，不表示所有功能均不可用。应先确认冻结合同是否正式更新，若已批准则更新审计期望，否则由接口负责人修复。

| ID | 历史要求 | 当前观察 | 建议协调 / 状态 |
|---|---|---|---|
| M7-API-01 | GET `/api/v1/orders/menu/{id}` | 审计未找到对应路由，菜单列表仍可用 | 菜单/点餐负责人 / VERIFY CONTRACT |
| M7-API-02 | PATCH `/api/v1/orders/{id}/status` | 该路径不满足检查；员工 PATCH `/api/v1/staff/orders/{id}` 已实测 | 点餐/员工负责人 / VERIFY CONTRACT |
| M7-API-03 | GET `/api/v1/reviews` | 对应历史列表路由检查 false | 评价负责人 / VERIFY CONTRACT |
| M7-API-04 | GET `/api/v1/reviews/moderation` | 对应历史待审列表路由检查 false | 评价负责人 / VERIFY CONTRACT |
| M7-API-05 | PATCH `/api/v1/reviews/{id}/moderation` | 对应历史审核更新路由检查 false | 评价负责人 / VERIFY CONTRACT |
| M7-API-06 | GET `/api/v1/analytics/recommendations` | 当前源码为带 `{customer_id}` 的推荐路径 | 经理分析/推荐负责人 / VERIFY CONTRACT |

证据：[system-audit.json](evidence/system-audit.json)。待核对项暂不硬性分配 P0–P3，确认业务影响后定级。

## C. 静态审查风险（未作独立实测）

| ID | 源码风险 | 建议验证 |
|---|---|---|
| M7-RISK-01 | `src/application/review/service.py` 的 OrderServiceStub 校验恒为 True | 用未购买菜品、他人订单和未完成订单进行授权与订单关联专项测试；由评价/点餐负责人确认真实服务接入 |
| M7-RISK-02 | `src/presentation/api/routers/admin_review.py` 中存在临时员工身份实现 | 在正式挂载审核路由前完善真实角色认证，并验证匿名/顾客拒绝、授权人员可审核 |

风险不计入自动化失败数，不宣称已独立复现。审核路由可达性问题与 API-04/05 相关，但不是同一个安全断言。

## D. 尚未执行的验收事项

- 目标候选版本 MySQL 50 并发×10 轮、真实事务丢失更新及跳过的两项评价测试。
- 评价审核前、审核通过后、审核拒绝后的统计及榜单一致性。
- 优惠券实付金额、订单结算、积分及经理入账的同一交易链路；推荐功能及未覆盖的 UI。
- 联合全量回归、CI、缺陷复验与阻塞级缺陷关闭判定。

## E. 复验更新规则

每次更新记录修复 commit、测试环境、实际 HTTP/业务码/数据库结果、证据路径与复验日期；只在实际复验通过后标记 CLOSED。契约差异经负责人确认正式变更时记录合同版本或 PR。不得仅为使审计全绿而删除断言、修改结果或关闭缺陷。
