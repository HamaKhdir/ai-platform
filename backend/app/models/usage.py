import uuid
from datetime import date

from sqlalchemy import BigInteger, Date, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Usage(Base):
    __tablename__ = "usage"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    questions: Mapped[int] = mapped_column(Integer, server_default="0")
    llm_prompt_tokens: Mapped[int] = mapped_column(BigInteger, server_default="0")
    llm_completion_tokens: Mapped[int] = mapped_column(BigInteger, server_default="0")
