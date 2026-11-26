"""确定性意图识别（阶段 3 / W3）。

设计取舍：
- 指引明确「先用确定的业务路由处理请求，再让 LLM 负责需要语言理解与生成的部分」。
  W3 不引入 LLM / API Key，用关键词规则即可完成路由测试，CI 可以离线跑；
- 规则只是可替换的实现细节：节点读的是 state["intent"]，W6 之后可以把本函数
  换成 LLM 分类器，路由与下游节点都不用改；
- 匹配顺序即优先级：历史查询 > 创建工单 > 综合分析 > 状态查询 > 知识问答。
  例如「上次创建工单为什么失败」同时命中"创建工单"和"上次"，必须归到历史查询；
  否则会误触发一次有副作用的工单创建，这是不可接受的错误。
"""

from app.agent.state import Intent

_HISTORY_MARKERS = ("上次", "历史", "之前", "记录", "执行日志", "为什么失败")
_TICKET_MARKERS = ("创建工单", "新建工单", "开工单", "提工单", "报障", "故障工单", "创建故障工单")
_ANALYSIS_MARKERS = ("分析报告", "综合分析", "生成报告", "汇总分析")
_STATUS_MARKERS = ("服务状态", "当前状态", "状态查询", "查询状态", "是否可用", "健康检查")
_KNOWLEDGE_MARKERS = ("排查", "怎么", "如何", "为什么", "文档", "知识", "原因")


def detect_intent(text: str) -> Intent:
    """把用户输入映射到五类场景之一。

    纯函数、无副作用、无 IO：单测可以直接覆盖全部分支，不依赖网络或数据库。
    """
    normalized = text.strip().lower()
    if any(marker in normalized for marker in _HISTORY_MARKERS):
        return "history"
    if any(marker in normalized for marker in _TICKET_MARKERS):
        return "ticket"
    if any(marker in normalized for marker in _ANALYSIS_MARKERS):
        return "analysis"
    if any(marker in normalized for marker in _STATUS_MARKERS):
        return "status"
    # 知识问答是默认兜底：宁可答"知识库尚未索引"，也不能误判为有副作用的操作。
    return "knowledge"
