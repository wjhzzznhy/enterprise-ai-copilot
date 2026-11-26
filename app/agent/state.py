"""AgentState：工作流状态的唯一契约。

面试考点（为什么 State 这么设计）：
1. State 是 Checkpointer 的序列化对象，必须只含 JSON 可序列化的数据。
   因此这里全是 str / dict / list，不放 AsyncSession、HTTP Client、LLM 实例。
2. 三类 ID 刻意分开：conversation_id（业务会话）、thread_id（工作流线程）、
   request_id（一次 HTTP 请求追踪）。thread_id 不是随机值，由 conversation_id
   经 UUIDv5 派生（见 services/conversation.py:derive_thread_id）。
3. total=False 表示节点只声明自己负责的字段，读的时候一律用 .get()。
   LangGraph 的通道更新是"局部合并"，节点返回哪些键就只更新哪些键。
4. operation_plan / tool_result 也是结构化 dict，而不是 ORM 对象：
   W4 审批恢复、W5 MCP 调用都要从 Checkpoint 里读回这些值，ORM 对象无法安全序列化。
"""

from typing import Any, Literal, TypedDict

# 五类业务场景对应五个意图。用 Literal 而不是任意字符串：
# 路由函数返回错误字符串时，静态检查就能发现拼写错误。
Intent = Literal["knowledge", "status", "ticket", "analysis", "history"]


class AgentState(TypedDict, total=False):
    """一次请求在工作流中的可见状态。"""

    conversation_id: str
    thread_id: str
    request_id: str
    user_id: str
    user_input: str
    intent: str
    operation_plan: dict[str, Any] | None
    tool_result: dict[str, Any] | None
    answer: str
    error: str | None
