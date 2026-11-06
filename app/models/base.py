from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。

    单独放在 base.py 而不是 __init__.py：
    __init__.py 会 import 全部模型供 Alembic 收集 metadata，
    若基类与模型互相引用会形成循环导入。
    """
