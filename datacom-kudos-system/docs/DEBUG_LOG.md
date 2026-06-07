# Debug Configuration & Hypothesis Log

## 1. 基础环境核对 (Environment Checklist)
- Pydantic Version: v2.6.4 (Strictly Enforced)
- Web Framework: FastAPI
- Target SLO: < 50ms Response Latency for POST /api/kudos

## 2. 架构隐患审计 (Architectural Vulnerability Log)

### [BUG-001]: 异步读写竞态条件
- **Hypothesis (技术假设):** 在高并发读写下，后台协程原地修改 `PUBLIC_FEED_CACHE` 中的引用对象，可能导致 `GET /api/kudos/feed` 读取到部分修改的中间脏数据。
- **Remediation Prompt (准备对 AI 发出的修正指令):** 针对主线程通过GET /api/kudos/feed 遍历（O(50)）这个队列时，需要判断是否带有锁，如果锁为未解开状态，则需等待；同时后台在修改某个record状态或执行is_visible=flase的时候需要提前将锁锁住避免主线程遍历队列时读取到未被修改的脏数据。后台修改完后需要及时将锁解锁。
-正解如下：
- FastAPI 的核心是 单线程异步事件循环。这意味着，在任意一个绝对时间点上，只有一个协程在真正执行 CPU 计算。主线程在执行 GET /api/kudos/feed 遍历 O(50) 缓存时，由于它是纯 CPU 计算，期间没有 await 挂起，后台协程根本没有机会插进 CPU 来修改数据。因此，这里其实没有真正的多线程物理并行，也就不会发生 C 语言里那种硬件级别的内存交织。
- **真正的隐患在于语义不一致（Stale Data）：** 如果后台协程在执行 await 异步合规检查() 期间，主线程放行了 GET 请求，用户会读到 status="PENDING" 的中间态数据。更严重的是，Python 的 collections.deque 在迭代时，如果有另一个协程在 await 间隙向队列 append 或 pop，会直接触发运行时崩溃：RuntimeError: deque mutated during iteration。
- **大厂的工业级解法：快照读（Snapshot Read）与写时复制（Copy-On-Write）** 我们根本不需要昂贵的锁机制。因为我们的固定窗口只有 50（$O(50) \equiv O(1)$），在 GET 触发的一瞬间，直接用 list(PUBLIC_FEED_CACHE) 浅拷贝一份快照。遍历快照是安全的，而后台协程可以随意对原队列进行原子性的 append。
- **修正后的 Remediation Prompt 应写为：** “在 GET /api/kudos/feed 中，严禁直接迭代原始 deque。必须在方法入口处执行浅拷贝 snapshot = list(PUBLIC_FEED_CACHE) 实现读写隔离，随后对快照进行 $O(N)$ 过滤，彻底消除迭代期间队列被篡改导致的 RuntimeError。”

### [BUG-002]: 伪DFA导致的事件循环阻塞风险
- **Hypothesis (技术假设):** 文本敏感词探测若采用循环 HashSet，时间复杂度为 O(m*n)，大词库下将阻塞 FastAPI 的单线程事件循环。
- **Remediation Prompt (准备对 AI 发出的修正指令):** [待填 - 怎么把高CPU耗时的任务移出主事件循环？]对高CPU耗时的任务进行上锁。
- 正解如下：
- 在单线程异步模型里，锁（Lock）只能阻塞协程，不能释放 CPU。如果你的 DFA 匹配是一个耗时 500ms 的纯 CPU 计算密集型循环，你把它锁起来，它依然在主事件循环里疯狂压榨 CPU。在这 500ms 内，整个 FastAPI 进程是完全死掉的，所有并发进来的网络请求（SYN）全部在队列里排队直到超时。
- 在嵌入式里，高耗时的采样我们扔进定时器中断或另一个内核核心；在 Python 异步工程里，我们使用 asyncio.to_thread() 或者 loop.run_in_executor()。这会把 CPU 密集型的 DFA 匹配任务，直接空投到 FastAPI 背后的底层线程池（ThreadPoolExecutor） 中去执行，从而腾空主事件循环，让它继续以 < 1ms 的延迟响应其他用户的 POST 和 GET 请求。
- 修正后的 Remediation Prompt 应写为：

“将 src/utils/moderation.py 中的 async_dfa_moderation_task 重构。其内部的文本探测属于 CPU 密集型计算，必须使用 asyncio.to_thread(dfa_core_match, message) 将其分派至独立工作线程池执行，确保 FastAPI 主事件循环不被阻塞，维持核心端点高吞吐响应。”