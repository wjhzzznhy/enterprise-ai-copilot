"""LangGraph 工作流层（阶段 3 / W3 最小实现）。

分层约定：
- 本层只编排状态流转，不拼 SQL、不碰 HTTP Response；
- 节点通过 Runtime.context 拿到请求级 Service，Service 再由 Repository 访问数据库；
- State 只放可序列化数据；数据库连接、Session、模型对象一律放在 context，不进 State。
"""
