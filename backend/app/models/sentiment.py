"""
Modelo relacional para almacenar los análisis de sentimiento generados por el LLM.
Evita recalcular noticias ya evaluadas por el mismo modelo y habilita métricas agregadas.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.article import Article


class ArticleSentiment(Base):
    """Resultado de análisis de sentimiento persistido en SQLite para un artículo."""

    __tablename__ = "article_sentiments"
    __table_args__ = (
        UniqueConstraint("article_id", "model_name", name="uq_article_sentiment_model"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("articles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    affected_tickers: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
        nullable=False,
    )

    article: Mapped["Article"] = relationship("Article", back_populates="sentiments")

    def __repr__(self) -> str:
        return (
            f"<ArticleSentiment(id={self.id}, article_id={self.article_id}, "
            f"label='{self.label}', score={self.score}, model='{self.model_name}')>"
        )
