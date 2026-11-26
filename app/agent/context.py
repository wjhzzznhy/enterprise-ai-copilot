"""运行期依赖注入容器。

LangGraph 1.x 的 Runtime.context 是 run-scoped 的：
- 它不会写进 Checkpoint，因此可以放 AsyncSession / Service 这类不可序列化对象；
- 每次 ainvoke 传一个当前请求的服务实例，天然避免把数据库连接塞进全局图对象；
- 图本身可以编译一次、被所有请求共享，Checkpointer 也只保留一份。

这就是"State 可序列化"这条约束的落地方式：State 存事实，context 存能力。
"""

from dataclasses import dataclass

from app.services.ticket import TicketService


@dataclass(frozen=True, slots=True)
class AgentRuntimeContext:
    """节点可用的服务集合。

    ticket_service 可为 None：知识问答等只读分支不需要它；
    有副作用的分支必须先检查依赖存在，缺依赖时抛明确错误而不是静默降级。
    """

    ticket_service: TicketService | None = None
