"""Checkpointer 实例管理（阶段 3 / W3）。

W3 用 InMemorySaver：
- 足以验证"同一 thread_id 恢复上下文、不同 thread_id 互不干扰"；
- 进程重启后 Checkpoint 丢失是可以接受的，因为崩溃恢复的权威事实来源是
  tool_execution_logs（见 README 数据模型契约），不是 Checkpoint；
- W4 若需要跨进程暂停/恢复，再换成持久化实现，图的接口不用变。

所有 Checkpoint 都独立存储，不写进 conversations / tickets 等业务表。
"""

from functools import lru_cache

from langgraph.checkpoint.memory import InMemorySaver


@lru_cache(maxsize=1)
def get_checkpointer() -> InMemorySaver:
    return InMemorySaver()
