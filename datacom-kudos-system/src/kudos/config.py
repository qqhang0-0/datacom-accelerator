from collections import deque
from typing import Set

# =====================================================================
# 1. 高并发公开流内存底座 (SLA & Cache Strategy)
# =====================================================================
PUBLIC_FEED_CACHE: deque = deque(maxlen=50)

# =====================================================================
# 2. 动态敏感词库内存底座 (Dynamic Moderation Strategy)
# =====================================================================
INITIAL_SENSITIVE_WORDS = {"badword", "abuse", "leak", "toxic", "fraud"}
DYNAMIC_SENSITIVE_WORDS_KEY: Set[str] = set(INITIAL_SENSITIVE_WORDS)

# =====================================================================
# 3. 环境与性能审计阈值配置 (System Thresholds)
# =====================================================================
API_SLO_MS: int = 50
MAX_KUDOS_PER_DAY: int = 10
DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 8000
