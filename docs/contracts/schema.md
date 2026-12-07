# Schema Contract
## dining_table 餐桌表
| 字段 | 类型 | 约束 | 说明 |
| ---- | ---- | ---- | ---- |
| id | int | PK, autoincrement | 主键 |
| table_no | str | unique, not null | 桌号 |
| zone | str | nullable | 区域标识，null 代表未划分区域 |
| seats | int | not null | 座位数量 |
| status | str | not null | 餐桌状态 |

### 业务规则
- zone：业务录入划分，无固定枚举，用于区域统计、区域预约筛选
- 统计口径：统计总数时统计所有有效、未删除记录
- status：用于翻台率、预约判断桌位占用状态

### 权威说明
本表权威来源：代码内 SQLAlchemy 模型 + Alembic 迁移脚本，schema.sql 为旧草稿，不作为基准。
