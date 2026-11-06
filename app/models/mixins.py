from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column


class TimestampMixin:
    """统一时间戳。

    server_default=func.now() 让数据库自己填时间，避免应用服务器时钟不一致；
    updated_at 的 onupdate 由 SQLAlchemy 在 UPDATE 时生成，属于客户端行为，
    迁移里只需建 server_default，不需要数据库触发器。
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
