class AppError(Exception):
    """业务异常基类。"""

    status_code = 500
    code = "internal_error"
    message = "内部错误"

    def __init__(self, message: str | None = None) -> None:
        # 允许实例化时带上下文信息，统一异常处理器读的是 self.message
        self.message = message or type(self).message
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    message = "资源不存在"


class ConflictError(AppError):
    """资源状态冲突：例如同一幂等键的操作正在执行中。"""

    status_code = 409
    code = "conflict"
    message = "资源状态冲突"


class PermissionDeniedError(AppError):
    status_code = 403
    code = "permission_denied"
    message = "无权限执行该操作"


class ExternalServiceError(AppError):
    status_code = 502
    code = "external_service_error"
    message = "外部服务调用失败"
