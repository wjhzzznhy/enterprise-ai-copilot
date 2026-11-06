from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# PostgreSQL 用 JSONB（可建 GIN 索引、支持高效键值查询），
# SQLite 单测回退到普通 JSON，保持跨库可移植。
JsonObject = JSON().with_variant(JSONB(), "postgresql")
