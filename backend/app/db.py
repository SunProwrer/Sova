import os
from sqlalchemy import (create_engine, String, Integer, Float, Boolean, ForeignKey, JSON, UniqueConstraint, Index, Text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql+psycopg://quiz:quiz@db:5432/quiz')
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **({'connect_args': {'check_same_thread': False}} if DATABASE_URL.startswith('sqlite') else {}))
Session = sessionmaker(bind=engine, expire_on_commit=False)
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(250))
    created_at: Mapped[float] = mapped_column(Float)
class Quiz(Base):
    __tablename__ = 'quizzes'
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    access: Mapped[str] = mapped_column(ForeignKey('access_types.code'))
    status: Mapped[str] = mapped_column(ForeignKey('quiz_statuses.code'))
    room_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[float] = mapped_column(Float)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
class Question(Base):
    __tablename__ = 'questions'
    id: Mapped[int] = mapped_column(primary_key=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey('quizzes.id', ondelete='CASCADE'), index=True)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    image: Mapped[str | None] = mapped_column(String(200), nullable=True)
    answer_type: Mapped[str] = mapped_column(ForeignKey('answer_types.code'))
    points: Mapped[int] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint('quiz_id','position'),)
class Option(Base):
    __tablename__ = 'answer_options'
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey('questions.id', ondelete='CASCADE'), index=True)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    image: Mapped[str | None] = mapped_column(String(200), nullable=True)
    correct: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (UniqueConstraint('question_id','position'),)
class Game(Base):
    __tablename__ = 'game_sessions'
    id: Mapped[int] = mapped_column(primary_key=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey('quizzes.id'), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    room_code: Mapped[str | None] = mapped_column(String(6), unique=True, nullable=True)
    original_code: Mapped[str] = mapped_column(String(6))
    status: Mapped[str] = mapped_column(ForeignKey('session_statuses.code'))
    access: Mapped[str] = mapped_column(ForeignKey('access_types.code'))
    room_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    current: Mapped[int] = mapped_column(Integer, default=0)
    revealed: Mapped[bool] = mapped_column(Boolean, default=False)
    deadline: Mapped[float | None] = mapped_column(Float, nullable=True)
    remaining: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[float] = mapped_column(Float)
    started_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    ended_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0)
class Participant(Base):
    __tablename__ = 'participants'
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey('game_sessions.id'), index=True)
    name: Mapped[str] = mapped_column(String(60))
    score: Mapped[int] = mapped_column(Integer, default=0)
    joined_at: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint('session_id','name'),)
class Answer(Base):
    __tablename__ = 'participant_answers'
    id: Mapped[int] = mapped_column(primary_key=True)
    participant_id: Mapped[int] = mapped_column(ForeignKey('participants.id'), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey('game_sessions.id'), index=True)
    question_index: Mapped[int] = mapped_column(Integer)
    selected: Mapped[list] = mapped_column(JSON)
    correct: Mapped[bool] = mapped_column(Boolean)
    points: Mapped[int] = mapped_column(Integer)
    answered_at: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint('participant_id','question_index'),)
class AccessType(Base):
    __tablename__ = 'access_types'
    code: Mapped[str] = mapped_column(String(24), primary_key=True)
class QuizStatus(Base):
    __tablename__ = 'quiz_statuses'
    code: Mapped[str] = mapped_column(String(24), primary_key=True)
class SessionStatus(Base):
    __tablename__ = 'session_statuses'
    code: Mapped[str] = mapped_column(String(24), primary_key=True)
class AnswerType(Base):
    __tablename__ = 'answer_types'
    code: Mapped[str] = mapped_column(String(24), primary_key=True)
LOOKUPS = [(AccessType,['public','private']), (QuizStatus,['draft','published']), (SessionStatus,['lobby','running','paused','finished','cancelled']), (AnswerType,['text','image'])]
def seed(db):
    for cls, codes in LOOKUPS:
        for code in codes:
            if not db.get(cls,code): db.add(cls(code=code))
    db.commit()
