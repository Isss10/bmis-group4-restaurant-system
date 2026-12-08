# M7 测试用例矩阵（12月8日预回归复核）

本矩阵分别保留两个基线，不将用例数相加。M4 结果来源于其提供的原始资料；M7 收集日志只证明选中情况，不证明执行结果。正式回归时填写统一 SHA、执行结果与证据链接。

## 1. MySQL CI 用例（656fa6c）

| ID | pytest node ID | M4 CI / M7收集核对 | 后续 |
|---|---|---|---|
| CI-01 | `tests/integration/test_loyalty_mysql.py::test_completed_order_event_is_concurrently_idempotent` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-02 | `tests/integration/test_loyalty_mysql.py::test_same_user_coupon_can_only_be_redeemed_once_concurrently` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-03 | `tests/integration/test_member4_booking_mysql.py::test_single_winner_for_a_shared_slot` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-04 | `tests/integration/test_membership_mysql.py::test_parallel_registration_keeps_one_normalized_email` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-05 | `tests/integration/test_membership_mysql.py::test_parallel_refresh_issues_one_successor_then_replay_revokes_family` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-06 | `tests/integration/test_membership_mysql.py::test_parallel_admin_demotions_preserve_one_active_admin[self-demotion]` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-07 | `tests/integration/test_membership_mysql.py::test_parallel_admin_demotions_preserve_one_active_admin[mutual-demotion]` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-08 | `tests/integration/test_membership_mysql.py::test_audit_failure_rolls_back_user_and_session_revocation_in_mysql` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-09 | `tests/integration/test_membership_mysql.py::test_mysql_membership_upgrade_and_rollback_preserve_prior_data` | M4 CI通过；M7已收集 | 最终统一版本复跑 |
| CI-10 | `tests/integration/test_ordering_mysql.py::test_placeholder_to_avoid_empty_module` | 未选中；无条件 skip 的占位 | M5补真实断言 |
| CI-11 | `tests/integration/test_smoke_integration.py::test_health_ok` | 未选中 | 补 integration marker；隔离 CI 实测 |
| CI-12 | `tests/integration/test_smoke_integration.py::test_root_index` | 未选中 | 补 integration marker；隔离 CI 实测 |
| CI-13 | `tests/integration/test_smoke_integration.py::test_me_without_token_is_401` | 未选中 | 补 integration marker；隔离 CI 实测 |
| CI-14 | `tests/concurrency/test_concurrent_booking.py::test_exactly_one_booking_wins[0]` | 未选中 | 旧版夹具/契约审查；不直接激活 |
| CI-15 | `tests/concurrency/test_concurrent_booking.py::test_exactly_one_booking_wins[1]` | 未选中 | 旧版夹具/契约审查；不直接激活 |
| CI-16 | `tests/concurrency/test_concurrent_booking.py::test_exactly_one_booking_wins[2]` | 未选中 | 旧版夹具/契约审查；不直接激活 |
| CI-17 | `tests/concurrency/test_concurrent_booking.py::test_exactly_one_booking_wins[3]` | 未选中 | 旧版夹具/契约审查；不直接激活 |
| CI-18 | `tests/concurrency/test_concurrent_booking.py::test_exactly_one_booking_wins[4]` | 未选中 | 旧版夹具/契约审查；不直接激活 |

## 2. M4 历史接口与业务审计（656fa6c）

| ID | 原始检查名称 | 结果 |
|---|---|---|
| API-01 | POST /api/v1/auth/register | 通过 |
| API-02 | POST /api/v1/auth/login | 通过 |
| API-03 | POST /api/v1/auth/refresh | 通过 |
| API-04 | POST /api/v1/auth/logout | 通过 |
| API-05 | POST /api/v1/users | 通过 |
| API-06 | PATCH /api/v1/users/{id}/role | 通过 |
| API-07 | PATCH /api/v1/users/{id}/status | 通过 |
| API-08 | GET /api/v1/reservations | 通过 |
| API-09 | GET /api/v1/reservations/availability | 通过 |
| API-10 | POST /api/v1/reservations/{id}/confirm | 通过 |
| API-11 | PATCH /api/v1/reservations/{id}/status | 通过 |
| API-12 | POST /api/v1/reservations/expire-holds | 通过 |
| API-13 | GET /api/v1/orders/menu | 通过 |
| API-14 | GET /api/v1/orders/menu/{id} | 历史路径差异，待合同核对 |
| API-15 | POST /api/v1/orders | 通过 |
| API-16 | GET /api/v1/orders/{id} | 通过 |
| API-17 | PATCH /api/v1/orders/{id}/status | 历史路径差异，待合同核对 |
| API-18 | GET /api/v1/staff/reservations | 通过 |
| API-19 | PATCH /api/v1/staff/reservations/{id} | 通过 |
| API-20 | GET /api/v1/staff/orders | 通过 |
| API-21 | PATCH /api/v1/staff/orders/{id} | 通过 |
| API-22 | GET /api/v1/reviews | 历史路径差异，待合同核对 |
| API-23 | GET /api/v1/reviews/moderation | 历史路径差异，待合同核对 |
| API-24 | PATCH /api/v1/reviews/{id}/moderation | 历史路径差异，待合同核对 |
| API-25 | GET /api/v1/analytics/summary | 通过 |
| API-26 | GET /api/v1/analytics/revenue | 通过 |
| API-27 | GET /api/v1/analytics/table-turnover | 通过 |
| API-28 | GET /api/v1/analytics/demand-heatmap | 通过 |
| API-29 | GET /api/v1/analytics/no-show-rate | 通过 |
| API-30 | GET /api/v1/analytics/recommendations | 历史路径差异，待合同核对 |
| API-31 | GET /api/v1/membership/me | 通过 |
| API-32 | GET /api/v1/membership/points | 通过 |
| API-33 | POST /api/v1/membership/points/redeem | 通过 |
| API-34 | GET /api/v1/membership/tiers | 通过 |
| API-35 | POST /api/v1/membership/tiers | 通过 |
| API-36 | GET /api/v1/membership/coupons | 通过 |
| API-37 | POST /api/v1/membership/coupons | 通过 |
| API-38 | POST /api/v1/membership/coupons/issue | 通过 |
| API-39 | POST /api/v1/membership/coupons/quote | 通过 |
| API-40 | POST /api/v1/membership/coupons/redeem | 通过 |
| API-41 | POST /api/v1/membership/admin/points/adjust | 通过 |
| API-42 | POST /api/v1/membership/admin/points/expire | 通过 |
| API-43 | POST /api/v1/membership/events/orders/{id}/completed | 通过 |
| API-44 | login and identity | 通过 |
| API-45 | second booking conflicts | 通过 |
| API-46 | reservation visible to staff | 通过 |
| API-47 | analytics anonymous HTTP 401 code 30001 | 通过 |
| API-48 | analytics customer HTTP 403 code 30003 | 通过 |
| API-49 | analytics waiter HTTP 403 code 30003 | 通过 |
| API-50 | analytics manager HTTP 200 code 0 | 通过 |
| API-51 | analytics admin HTTP 200 code 0 | 通过 |
| API-52 | server prices order | 通过 |
| API-53 | completed member order earns points | 通过 |
| API-54 | completion replay preserves balance | 通过 |
| API-55 | analytics reflects completed sale | 通过 |
| API-56 | membership replay preserves sales totals | 通过 |
| API-57 | completed order review | 通过 |
| API-58 | review ranking envelope timestamp | 业务未通过 |
| API-59 | unmoderated rating excluded from public ranking | 业务未通过 |

额外负向检查：未购买菜品可提交评价（M4报告复现 HTTP 201/code 0），不计入上表。

## 3. M7 五模块 UI/API 实测（45786b7）

| ID | 原始检查名称 | 结果 |
|---|---|---|
| E2E-01 | analytics_completed_sale_api | 通过 |
| E2E-02 | booking_via_ui | 通过 |
| E2E-03 | checkout_via_ui_and_database | 通过 |
| E2E-04 | completed_order_review_api | 通过 |
| E2E-05 | duplicate_booking_ui_http_409_code_20001 | 通过 |
| E2E-06 | final_order_and_reservation_persisted | 通过 |
| E2E-07 | loyalty_points_and_idempotency_api | 通过 |
| E2E-08 | manager_dashboard_ui | 通过 |
| E2E-09 | menu_loaded_ui | 通过 |
| E2E-10 | reservation_confirmed_via_api | 通过 |
| E2E-11 | reservation_list_route_accessible | 通过 |
| E2E-12 | review_ranking_timestamp | 未通过 |
| E2E-13 | staff_login_and_live_lists | 通过 |
| E2E-14 | ui_orders_accepted | 通过 |
| E2E-15 | ui_orders_completed | 通过 |
| E2E-16 | ui_orders_preparing | 通过 |
| E2E-17 | ui_orders_served | 通过 |
| E2E-18 | ui_reservations_completed | 通过 |
| E2E-19 | ui_reservations_seated | 通过 |
| E2E-20 | unmoderated_review_excluded | 未通过 |

## 4. M7 会员前端浏览器实测（45786b7）

| ID | 原始检查名称 | 结果 |
|---|---|---|
| MEM-01 | admin_create_waiter_ui | 通过 |
| MEM-02 | admin_login_and_account_list_ui | 通过 |
| MEM-03 | customer_login_and_profile_ui | 通过 |
| MEM-04 | customer_logout_ui | 通过 |
| MEM-05 | customer_registration_ui | 通过 |
| MEM-06 | httponly_refresh_cookie_and_no_token_storage_keys | 通过 |
| MEM-07 | session_restored_after_reload | 通过 |

## 5. 最终回归填写项

统一版本 SHA、CI 运行号、单元/集成 XML、覆盖率、未选中及跳过理由、缺陷复验结果、最终结论：均待最终统一版本实际执行后更新。
