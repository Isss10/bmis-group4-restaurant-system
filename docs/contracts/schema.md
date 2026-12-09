### dining_tables 餐桌表
| 字段 | 类型 | 约束 | 说明 |
| ---- | ---- | ---- | ---- |
| id | int | primary key | 自增主键 |
| table_no | varchar(20) | not null, unique | 桌号，业务唯一标识 |
| zone | varchar(50) | not null | 区域，用于区域统计、筛选 |
| seats | int | not null | 最大座位容量，用于区域容量统计 |
| status | varchar(20) | not null | 餐桌状态：available / occupied / inactive |

### 业务规则
- zone：业务录入划分，无固定枚举，用于区域统计、区域预约筛选
- 统计口径：统计总数时，**inactive 停用桌不计入翻台率分母**
- status：用于翻台率计算、预约判断桌位占用状态

### 权威说明
本表权威来源：代码内 SQLAlchemy 模型。
当前 Alembic 自动迁移受其他模块报错阻塞，待其余模块问题修复后，再生成正式迁移版本；schema.sql 为旧草稿，不作为表结构基准，本表以 SQLAlchemy 模型为准。

> 下方为 SQLite 输出，MySQL 可直接兼容执行；如需严格 MySQL 风格，将 `INTEGER` 替换为 `INT`。

```sql
CREATE TABLE dining_tables (
    id INTEGER NOT NULL,
    table_no VARCHAR(20) NOT NULL,
    zone VARCHAR(50),
    seats INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_dining_tables_table_no UNIQUE (table_no)
);

INSERT INTO dining_tables (table_no, zone, seats, status)
VALUES
('A01', 'main', 2, 'available'),
('A02', 'main', 4, 'available'),
('B01', 'terrace', 6, 'available'),
('B02', 'terrace', 8, 'occupied'),
('C01', 'private', 10, 'inactive');
