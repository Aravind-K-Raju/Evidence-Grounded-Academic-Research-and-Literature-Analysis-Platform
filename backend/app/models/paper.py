from sqlalchemy import Column, Integer, String, Text, DateTime, UniqueConstraint, ForeignKey, func
from sqlalchemy.orm import relationship
from app.database.connection import Base

class Paper(Base):
    __tablename__ = "papers"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    source = Column(String(50), nullable=True, default="arXiv")
    external_id = Column(String(100), nullable=True, index=True)
    title = Column(Text, nullable=False)
    authors = Column(Text, nullable=True)
    abstract = Column(Text, nullable=True)
    publication_year = Column(Integer, nullable=True)
    venue = Column(String(255), nullable=True)
    doi = Column(String(255), nullable=True)
    url = Column(Text, nullable=True)
    keywords = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_source_external_id"),
    )

class SearchHistory(Base):
    __tablename__ = "search_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    query = Column(String(500), nullable=False)
    mode = Column(String(50), nullable=True, default="lexical")
    top_k = Column(Integer, nullable=True, default=10)
    input_type = Column(String(50), nullable=True, default="single_line")
    searched_at = Column(DateTime, server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="search_history")
