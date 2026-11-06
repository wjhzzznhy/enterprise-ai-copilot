import uuid

from sqlalchemy import String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import UserRole
from app.models.mixins import TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("username", name="uq_users_username"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 用 String + Python 侧枚举校验，而不是 PostgreSQL 原生 ENUM：
    # 原生 ENUM 增减取值需要额外迁移，早期迭代成本高
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UserRole.EMPLOYEE.value
    )
