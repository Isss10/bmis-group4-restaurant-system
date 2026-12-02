# PR #34 集成：需要各位配合的事项

**发件人**：KEYING CHEN (Member2)
**日期**：2026-11-30
**PR**：#34 `feature/reservation-state-machine`，当前头 `8d01290`

---

## 一、一句话结论

PR #34 的 CI 现在是红的（**13 failed / 456 passed**），**不是预订模块有 bug**，而是它还没和 M3、M10 的测试适配合到一起。我在临时分支上实测过三方合并：

| 检查项 | 结果 |
|---|---|
| 全量 `pytest tests/unit` | **470 passed, 0 failed, 2 skipped** |
| `alembic heads` | 单头 `b7e4c1a9d2f3` |
| `ruff` / `ruff format` / `black` | 全部通过 |

只差一步：**M3、M10 把各自的适配分支 rebase 到 `8d01290`**（你们俩其实早就改完并推了，只是分支基于旧头 `aab5395`，缺我 11-30 推的迁移修复）。

---

## 二、需要 M3 配合（RANXI HE）

把 `fix/staff-tests-reservation-contract` rebase 到 `8d01290` 再推：

```bash
git fetch origin
git checkout fix/staff-tests-reservation-contract
git rebase origin/feature/reservation-state-machine      # 8d01290
git push --force-with-lease origin fix/staff-tests-reservation-contract
```

- **预计 0 冲突**（我 `merge-tree` 预演 + 实际 rebase 都验证过，成功且无冲突）。
- 用 `--force-with-lease` 而非 `--force`：远端若在你 rebase 期间被别人推过，它会拒绝而不是覆盖对方提交。

---

## 三、需要 M10 配合（RONG CONG / Arrokoth777）

把 `codex/member10-m2-contract` rebase 到 `8d01290`，会撞 **1 个文件冲突**：

```bash
git fetch origin
git checkout codex/member10-m2-contract
git rebase origin/feature/reservation-state-machine      # 8d01290
# 冲突: tests/unit/test_membership_schema.py
git checkout --theirs tests/unit/test_membership_schema.py   # 取你自己的版本
git add tests/unit/test_membership_schema.py
git rebase --continue
```

⚠️ **rebase 的 `--ours`/`--theirs` 与 merge 相反**（我实测确认，非凭印象）：rebase 先把 upstream 检出成 HEAD，再重放你的提交，所以 `<<<<<<< HEAD` 侧是 **PR #34 旧版**，`>>>>>>>` 侧才是**你的新版**。要保留自己的改动用 **`--theirs`**。

冲突 3 处，**全取你的版本**（即上面的 `--theirs`）：

| 位置 | 旧版 | 你的版本（取这个） |
|---|---|---|
| 迁移头断言 | `get_heads() == ["0005"]` + 写死全链 | `len(heads) == 1` + 包含关系断言 |
| 循环内表集合 | `... \| {dishes,orders,order_items} \| _LOYALTY_TABLES` | `before_tables \| _AUTH_TABLES` |
| 末尾表集合 + `_LOYALTY_TABLES` 常量 | 含 `_LOYALTY_TABLES` | 已删该常量 |

取你的版本的理由：写死 revision id 任何人加迁移都会破（你改成 `len(heads)==1` 是对的）；旧版断言里的 `dishes`/`points_ledger` 等表来自 `97393cdd0b6c`/`0005`，而测试 `upgrade("0004")` 阶段根本不存在。

⚠️ **别把升级目标改回 `head`**：会换成另一种失败——测试在 `0003` 反射出的 `Table` 对象仍带 `reservation_time` 列，升到 head 后该列已被删，`SELECT` 报 `no such column`。维持 `upgrade("0004")` 即可，不影响 CI 转绿。

---

## 四、合并顺序（请组长定）

建议 **M3 先、M10 后**（M3 无冲突，先合能让 M10 少一次冲突面），最后合 PR #34。三步我都在临时分支实跑过：

| 实测项 | 结果 |
|---|---|
| M3 rebase 到 `8d01290` | ✅ 成功，0 冲突 |
| M10 rebase 到 `8d01290` | ✅ 成功，1 处冲突，`--theirs` 解决后通过；其两文件 **27 passed** |
| 三方全部合齐 | ✅ **470 passed, 0 failed**；`alembic heads` 单头；格式三连全过 |

（另一种做法是三方合到一个分支由我代推、组长一次审，但 PR 里会混进你们两位的提交、归属不清，且需你们同意代推。我没有代推任何东西。）

---

## 五、各自 rebase 后的自查

```bash
pytest tests/unit -q                              # 期望 0 failed
alembic heads                                     # 期望只输出 b7e4c1a9d2f3 (head)
ruff check src tests && ruff format --check src tests && black --check src tests
```

CI 必需检查 `ci-passed` 依赖 `test-unit`，而 `test-unit` 跑**全量** `tests/unit`——任一模块失败都会挡住整个 PR，这就是三方必须合到一起才绿的原因。

---

## 六、其他需要配合的事项（不阻塞 PR #34，但需有人认领）

### 6.1 给 M4 / M7：并发测试没在 CI 里跑（今天 11-30 是它的节点）

`tests/concurrency/test_concurrent_booking.py` 只有 `skipif`、**缺 `concurrency` marker**，被 CI 的 `-m "integration or concurrency"` 过滤掉了（`1/10 collected, 9 deselected`）。`ARCHITECTURE.md` §5.4 称它是「Objective (d) 在仓库里最重要的产物」，但至今一次都没在 CI 跑过。

最小改法：顶部 `pytestmark = [pytest.mark.concurrency, pytest.mark.skipif(...)]`，并在 `_one_booking()` 里带一个 customer 令牌（现在不带 `Authorization`，加上 marker 后会全部 401）。

好消息：它打的端点和字段（`POST /api/v1/reservations/book` + `slot_date`/`slot_start`/`party_size`）**与我的实现完全一致**，我实现时就是照它对齐的，字段层面不用改；`REPEATS=5 × N_WORKERS=10 = 50` 也与「50 并发预订测试」吻合。

### 6.2 给 M8：两件事

**(a) 请过目我对 `f43ea054b096` 的直接修改**

我 11-30 自查出迁移在「表里已有数据」时会崩，修了三个缺陷：

| # | 缺陷 | 后果 |
|---|---|---|
| 1 | `f43ea054b096` 用 `ADD COLUMN end_time DATETIME NOT NULL` 且无默认值 | SQLite 直接拒绝；MySQL 在 `STRICT_TRANS_TABLES` 下也拒绝。表里有数据就升不上去 |
| 2 | 它的 `downgrade()` 只删 `expires_at` 不删 `end_time` | 降一次再升就 `duplicate column name`，回滚路径是坏的 |
| 3 | 我的 `_upgrade_sqlite` 把生成列放进 batch 重建 | `cannot INSERT into generated column`（batch 用 `INSERT..SELECT` 复制数据会带上生成列） |

**我直接改了 `f43ea054b096` 而没有新增修正迁移**，理由是它是我 11-21 提交的、只在 PR #34 分支上、**从未进过 main**。但 CONTRIBUTING 说「已提交的迁移不改」——如果你认为这条规则对已推送的分支同样适用，我改成「还原原样 + 新增一个修正迁移」。请定。

顺带记两个 SQLite 限制，免得别人再踩：`ALTER TABLE ADD COLUMN ... STORED` 被拒绝（只允许 VIRTUAL，但模型声明 STORED，两方言不能不一致，所以生成列只能出现在 `CREATE TABLE`）；`server_default` 不能用 `CURRENT_TIMESTAMP`（非常量默认值）。

**(b) `dining_tables` 表缺失**

FR-RES-01 要求可用桌位查询返回「桌号、座位数、区域」，但 `src/data/schema/` 下没有桌位目录表，`reservations` 只存裸 `table_id`。所以我目前只能返回 `table_id` + 空闲时段，前端拿不到桌位属性。需要你建表后我再接上。

另外两个我自己拍的假设，不在冻结契约里，请组内确认：营业时间 `11:00–22:00`（最后入座 21:30）、`DEFAULT_TABLE_IDS = range(1,21)`（20 张桌）。

### 6.3 给 M1：预订状态值大小写不一致（REST 契约归属）

| 路由 | 返回 |
|---|---|
| `routers/reservation.py`（我的） | 小写 `"held"` / `"cancelled"` |
| `routers/staff.py`（M3 的） | 大写 `"HELD"` / `"CONFIRMED"` |

两边都有既有测试断言，改任一边都会破对方测试，所以我保留了现状。统一大小写属于 REST API 契约（归 M1），需要一个契约 PR + 三个前端负责人在场。**不阻塞 PR #34**，是否单独立项请组长定。
