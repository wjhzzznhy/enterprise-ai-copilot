import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.models.enums import UserRole


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_username(self, username: str) -> User | None:
        result = await self._session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        username: str,
        display_name: str,
        role: UserRole = UserRole.EMPLOYEE,
    ) -> User:
        entity = User(username=username, display_name=display_name, role=role.value)
        self._session.add(entity)
        await self._session.flush()
        return entity
