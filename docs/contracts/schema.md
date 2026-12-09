# Schema Contract
## dining_table 餐桌表
| 字段 | 类型 | 约束 | 说明 |
| ---- | ---- | ---- | ---- |
| id | int | PK, autoincrement | 主键，供其他模块外键关联 |
| table_no | str | unique, not null | 桌号，业务唯一标识（如 T001 / A01） |
| zone | str | nullable | 区域标识，例：main / terrace / private；允许为空 |
| seats | int | not null | 最大座位容量，用于区域容量统计 |
| status | str | not null, default="available" | 餐桌状态：available / occupied / inactive |

### 业务规则
- zone：业务录入划分，无固定枚举，用于区域统计、区域预约筛选
- 统计口径：统计总数时，**inactive 停用桌不计入翻台率分母**
- status：用于翻台率计算、预约判断桌位占用状态

### 权威说明
本表权威来源：代码内 SQLAlchemy 模型。
当前 Alembic 自动迁移受其他模块报错阻塞，后续模块修复后再生成正式迁移脚本；schema.sql 为旧草稿，不作为基准。
