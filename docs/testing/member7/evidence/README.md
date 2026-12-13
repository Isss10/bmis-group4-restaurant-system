# 证据与复现

本目录是原始证据的可审阅副本。原始 ZIP 的名称与 SHA-256、测试文件 SHA-256、截图 SHA-256 均见 [manifest.json](manifest.json)。JUnit 去掉本机 hostname 和绝对检出路径，coverage 的 source 归一为 `src`；JSON 保留实测检查值。完整日志及 `.coverage` 数据库留在本地证据目录，不放入 Git。截图未改图，均为合成测试数据。

| 文件 | 说明 |
|---|---|
| unit-tests.xml / coverage.xml | 2026-12-08 15:54–15:59 的完整本地后端回归；552/554 通过、2 跳过 |
| reservation-tests.xml | 七态预约 120 项专项复跑 |
| member7-lost-update.xml / member7-http.xml | M7 的两次专项运行；3 项已包含在完整回归 |
| system-audit.json | 53 项检查、8 false，包含接口契约与业务断言 |
| browser-audit.json | M4 基础浏览器审计复跑，已通过指定场景 |
| ui-results.json | 主系统五模块核心业务链路，18/20，两个评价失败 |
| membership-results.json | 独立会员前端，五步骤退出码 0、7/7 浏览器检查 |
| reproduction/ | 本次两个外部证据采集脚本的文本快照，非 CI 自动运行用例 |

## 真实截图索引

主系统：[菜单](screenshots/ui/01_menu.png)、[预约表单](screenshots/ui/02_booking_form.png)、[HELD](screenshots/ui/03_booking_held.png)、[CONFIRMED（API 确认后）](screenshots/ui/05_booking_confirmed_via_api.png)、[购物车](screenshots/ui/06_checkout.png)、[订单提交](screenshots/ui/07_order_submitted.png)、[员工登录](screenshots/ui/08_staff_login.png)、[员工后台](screenshots/ui/09_staff_live_lists.png)、[入座](screenshots/ui/10_reservation_seated.png)、[订单制作](screenshots/ui/11_order_preparing.png)、[订单完成](screenshots/ui/11_order_completed.png)、[预约完成](screenshots/ui/12_reservation_completed.png)、[经理看板](screenshots/ui/13_manager_dashboard.png)。

会员前端：[登录](screenshots/membership/01_membership_login.png)、[注册](screenshots/membership/02_customer_registration.png)、[个人资料](screenshots/membership/03_customer_profile.png)、[管理员列表](screenshots/membership/05_admin_accounts.png)、[创建账号表单](screenshots/membership/06_admin_create_account.png)、[创建员工后](screenshots/membership/07_admin_waiter_created.png)。

保留的另两张原图 `[04_duplicate_booking.png]` 与 `03_booking_held.png` 字节相同；`04_customer_logged_out.png` 与 `01_membership_login.png` 字节相同。两项行为以断言、响应状态及业务码为证，截图不独立证明其发生。

## 复现命令（项目根目录，隔离测试环境）

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit -q -rs --cov=src --cov-report=term-missing
.\.venv\Scripts\python.exe -m pytest tests/unit/test_reservation_repository.py -v -rs --no-cov
.\.venv\Scripts\python.exe -m pytest tests/unit/test_member7_lost_update.py tests/unit/test_member7_lost_update_http.py -v --no-cov
.\.venv\Scripts\python.exe -m scripts.member4_system_audit --strict
```

执行基础浏览器审计前需构建 `frontend/dist`，安装 Playwright 并配置可用浏览器。两个截图脚本的快照可在仓库外保存为 `.py` 并从原验收基线工作树执行，具有分支、SHA 和环境保护检查；不能在新的 SHA 上直接宣称适用。会员脚本安装锁定依赖并构建独立会员前端；不全局安装 pnpm。新的候选版本需要审核脚本与基线的一致性后再运行。

真实 MySQL 仅由获得授权的操作者在专用临时 CI/MySQL 环境执行，按仓库 CI 配置准备 `restaurant_test`，测试会创建、迁移并清理随机隔离数据库：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_member4_booking_mysql.py -m integration -v -rs --no-cov
```

该命令不是现有 MySQL 环境的初始化命令；没有隔离权限与配置时不得运行。仅有进程退出 0 不足以证明用例未跳过。当前基线的实测结果待追加。

所有原始文件由 M7 在本地留存并按需要交接给组内成员，不提交真实密钥、密码、Cookie、Token 或共享库数据。
