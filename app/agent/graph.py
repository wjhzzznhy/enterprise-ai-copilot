"""LangGraph 图定义：入口 → 意图分类 → 五分支 → END。

面试考点：
- 为什么不是单轮函数调用：状态要跨节点流转、条件路由要放进图里、暂停/恢复
  与 Checkpoint 由同一套运行时管理；W4 的 interrupt 直接挂在这个图上；
- path_map 为什么显式声明：把合法分支集中成一处契约，漏接边在编译期暴露；
- 图对象只编译一次并全局共享；请求级依赖通过 Runtime.context 注入（见 context.py）。
"""

from functools import lru_cache

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agent.checkpointer import get_checkpointer
from app.agent.context import AgentRuntimeContext
from app.agent.nodes.classify import classify_intent_node
from app.agent.nodes.history import history_node
from app.agent.nodes.operation import operation_node
from app.agent.nodes.placeholders import analysis_node, knowledge_node, status_node
from app.agent.nodes.routing import route_by_intent
from app.agent.state import AgentState

CompiledAgentGraph = CompiledStateGraph[AgentState, AgentRuntimeContext, AgentState, AgentState]

_LEAF_NODES = ("knowledge", "status", "analysis", "operation", "history")


def build_graph(checkpointer: BaseCheckpointSaver | None = None) -> CompiledAgentGraph:
    """构造图；传入 checkpointer 便于测试用独立实例，避免用例间互相污染。"""
    graph = StateGraph(AgentState, context_schema=AgentRuntimeContext)

    graph.add_node("classify_intent", classify_intent_node)
    graph.add_node("knowledge", knowledge_node)
    graph.add_node("status", status_node)
    graph.add_node("analysis", analysis_node)
    graph.add_node("operation", operation_node)
    graph.add_node("history", history_node)

    graph.set_entry_point("classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        route_by_intent,
        path_map={
            "knowledge": "knowledge",
            "status": "status",
            "ticket": "operation",
            "analysis": "analysis",
            "history": "history",
        },
    )
    for node in _LEAF_NODES:
        graph.add_edge(node, END)

    return graph.compile(checkpointer=checkpointer)


@lru_cache(maxsize=1)
def get_agent_graph() -> CompiledAgentGraph:
    """进程内共享的已编译图。Checkpointer 单例见 checkpointer.py。"""
    return build_graph(get_checkpointer())
