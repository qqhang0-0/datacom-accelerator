# 📄 Datacom 内部员工门户 Kudos System - 软件需求规范 (SRS) V2.0

## 1. 变更上下文与管理层愿景 (Change Context & Governance)

V1.0 基线回顾： 确立了员工互赠致谢（Kudos）的核心数据流、运行时强类型守卫（Pydantic）与 $O(1)$ 本地双端队列缓存机制。

V2.0 变更动因： 响应合规部门（Compliance Room）与 HR 部门的职场环境净网要求。系统必须支持管理员及合规审核员对不妥当言论、敏感泄密词汇进行事后审查与一键隐藏，同时必须在计算算力、存储和审计合规上死守底层防线。

### 1.1 用户故事演进 (User Stories)

[US-01] 员工核心流： 作为一名普通员工，我想要给同事发送致谢信，以便于公开表达感谢，并让全公司在仪表盘流中实时看到。

[US-02] 管理员控制流（新追加）： 作为系统合规管理员，我想要对违规、包含职场霸凌或泄露商业机密的用户致谢内容执行"一键隐藏"，以便于阻断有害言论的二次扩散，同时要求原始记录原地留痕以备法务调取。

---

## 2. 静态数据契约变更 (Data Schema Boundary V2.0)

在 V1.0 的基础载荷上，物理追加 `is_visible` 状态控制位。所有持久化层、内存缓存层与 API 传输层必须强行对齐以下 Schema（基于 JSON Schema 规范）：

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "KudosRecordSchema_V2.0",
  "type": "object",
  "properties": {
    "kudos_id": { "type": "string", "format": "uuid", "description": "全局唯一业务流水号，由后端通过 UUIDv4 算法生成" },
    "sender_id": { "type": "string", "format": "uuid", "description": "发送点赞的员工唯一识别码" },
    "receiver_id": { "type": "string", "format": "uuid", "description": "接收点赞的员工唯一识别码" },
    "message": { "type": "string", "minLength": 10, "maxLength": 500, "description": "致谢核心文本" },
    "status": { "type": "string", "enum": ["PENDING", "VERIFYING", "APPROVED", "REJECTED"] },
    "is_visible": { 
      "type": "boolean", 
      "default": true, 
      "description": "软删除标志：true 为公开可见，false 为管理员拉黑隐藏（审计数据仍留存数据库）" 
    },
    "created_at": { "type": "integer", "description": "毫秒级 Unix 时间戳" }
  },
  "required": ["kudos_id", "sender_id", "receiver_id", "message", "status", "is_visible", "created_at"]
}
```

---

## 3. 架构设计与第一性原理边界守卫 (Architectural Deep Dive)

> 注：本项目采用 Monorepo 结构，核心后端代码实现位于 `/datacom-kudos-system` 子目录中。

### 3.1 软删除审计留痕规则 (Soft Delete & Audit Trail)

硬性禁令： 严禁在数据库物理执行 `DELETE` 操作，掐断任何恶意抹除证据的可能。

物理流： 管理员执行删除时，后端调用 `UPDATE kudos_table SET is_visible = false WHERE kudos_id = :kudos_id`。

审计伴生日志（Audit Log）： 每次变更必须就地向专门的审计数据库/合规文件同步写入一行不可篡改的日志契约：

```json
{
  "timestamp": 1785632400000,
  "operator_id": "STRING_UUID",
  "action": "KUDOS_SOFT_DELETE",
  "target_kudos_id": "STRING_UUID",
  "reason": "STRING_TEXT_EXPLANATION"
}
```

### 3.2 读路径过滤守卫与 $O(1)$ 缓存一致性 (Read-Path Filtering)

- **技术痛点：** 进程内双端队列缓存 `collections.deque(maxlen=50)` 在高并发读取下，无法支持 $O(n)$ 的物理遍历删除（遍历会引入线程锁，拖垮主执行流）。
- **算法对策（你推导的 Read-Path 方案）：** 允许 `deque` 内部继续保留该对象的指针。但当普通员工请求主仪表盘公开流时，在输出流建立一道动态过滤网（Filter Guard）。
- **复杂度严格证明：**
$$\text{Output Feed} = x \in \text{PUBLICFEEDCACHE} \mid x.\text{isvisible} == \text{True}$$
由于 `deque` 的最大物理容量被 `maxlen=50` 死锁，该循环在任意高并发场景下的执行次数上限恒等于 50。在计算复杂度理论中，$$O(50) \equiv O(1)$$。用常数时间的极简内存判断，完美规避了数据库穿透和缓存物理剔除的性能黑洞。

### 3.3 动态敏感词库扩张与内存边界安全 (Dynamic Moderation Strategy)

- **业务连动：** 一旦合规审核员手动将某条未被自动识别的 Kudos 设为 `is_visible = false`，系统必须提取该 `message` 中的核心违规词，**异步（Async）** 同步更新至本地内存敏感词库中。
- **算法守卫：** 词库必须采用 **DFA（确定有穷自动机）** 或 **HashSet** 结构存储。
- **边界压力测试与算力推导：**
  - **时间复杂度：** 严禁使用 Python 的 `for word in list`（其时间复杂度为 $O(M \times N)$，会随词库膨胀崩溃）。DFA 匹配时间复杂度为 **$O(N)$**（$N$ 仅为用户输入的文本长度），检索性能与词库容量完全**解耦**。
  - **空间（内存）边界：** 设定最高水位线限额为 **100,000** 个违规词。单词平均内存开销按 64 字节（Bytes）计算：
  $$\text{Total Memory} = 100,000 \times 64 \text{ Bytes} \approx 6.4 \text{ MB}$$
  结论：整体内存开销控制在 10MB 以内，在工业级服务器架构中属于完全可忽略的安全级轻量资产，通过数学论证掐断"内存爆仓"的幻觉。

---

## 4. 优雅降级与 Fail-Safe 熔断机制 (Fallback)

- **隔离策略：** 当异步同步词库或审计日志写盘发生超时/锁死时，合规模块立即触发短路保护（Circuit Breaker）。
- **降级行为：** 系统优先将内存中对应对象的 `is_visible` 改为 `false`，确保主仪表盘实时对普通员工不可见，保护企业合规安全；同时将未完成的持久化操作推入后台重试队列（Retry Queue），绝对不阻塞、不崩溃核心提交接口。

