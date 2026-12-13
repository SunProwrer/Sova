from pydantic import BaseModel, Field, model_validator
from typing import Literal
import re
class Credentials(BaseModel):
    login: str = Field(min_length=3,max_length=80)
    password: str = Field(min_length=8,max_length=128)
class OptIn(BaseModel):
    text: str = Field(default='',max_length=1000)
    image: str | None = None
    correct: bool = False
class QuestionIn(BaseModel):
    text: str = Field(default='',max_length=2000)
    image: str | None = None
    answer_type: Literal['text','image'] = 'text'
    points: int = Field(default=1000,ge=1,le=100000)
    options: list[OptIn] = Field(min_length=2,max_length=12)
class QuizIn(BaseModel):
    title: str = Field(min_length=1,max_length=200)
    access: Literal['public','private']='public'
    password: str | None = Field(default=None,max_length=128)
    seconds: int | None = Field(default=30,ge=5,le=600)
    status: Literal['draft','published']='draft'
    questions: list[QuestionIn] = Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def validate_content(self):
        if not self.title.strip(): raise ValueError('Укажите название')
        for q in self.questions:
            for img in [q.image]+[o.image for o in q.options]:
                if img and not re.fullmatch(r'/uploads/[a-f0-9]{32}\.webp',img): raise ValueError('Недопустимый путь изображения')
            if self.status=='published':
                if not q.text.strip() or not any(o.correct for o in q.options): raise ValueError('Заполните вопрос и отметьте правильный ответ')
                if any(not (o.text.strip() if q.answer_type=='text' else o.image) for o in q.options): raise ValueError('Заполните все варианты')
        return self
class LaunchIn(BaseModel):
    code: str | None = Field(default=None,pattern=r'^\d{6}$')
class JoinIn(BaseModel):
    code: str = Field(pattern=r'^\d{6}$')
    name: str = Field(min_length=1,max_length=60)
    password: str = Field(default='',max_length=128)
class AnswerIn(BaseModel):
    question_index: int = Field(ge=0)
    selected: list[int] = Field(min_length=1,max_length=12)
class AccessIn(BaseModel):
    access: Literal['public','private']
    password: str | None = Field(default=None,max_length=128)
