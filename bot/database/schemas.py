from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict


# Схема для пользователей (User)
class UserBase(BaseModel):
    t_id: int
    username: Optional[str] = None
    first_name: str
    last_name: Optional[str] = None
    connection_time: Optional[datetime] = None
    operations_done: Optional[int] = 0
    open_dialogues: Optional[str] = None
    active_dialogue: Optional[str] = None
    recent_action: Optional[datetime] = None
    in_ban: Optional[bool] = False
    role: str = "user"

    class Config:
        from_attributes = True


class UserCreate(UserBase):
    pass


class UserUpdate(UserBase):
    pass


class UserResponse(UserBase):
    u_id: int

    # dialogues: List[DialogueResponse]

    class Config:
        from_attributes = True


# Схема для диалогов (Dialogue)
class DialogueBase(BaseModel):
    title: str
    topic: Optional[str] = None
    price: Optional[int] = None
    thread_id: Optional[int] = None
    creation_time: Optional[datetime] = None
    history: Optional[str] = None  # Новое поле для истории


class DialogueCreate(DialogueBase):
    user_id: int


class DialogueUpdate(DialogueBase):
    pass


class DialogueResponse(DialogueBase):
    d_id: int
    user: 'UserResponse'  # Рекурсивная ссылка на UserResponse

    class Config:
        from_attributes = True


# Схема для сокращений (Shortcut)
class ShortcutBase(BaseModel):
    title: str
    topic: Optional[str] = None


class ShortcutCreate(ShortcutBase):
    pass


class ShortcutUpdate(ShortcutBase):
    pass


class ShortcutResponse(ShortcutBase):
    s_id: int

    class Config:
        from_attributes = True


class FileBase(BaseModel):
    file_id: str
    file_type: str


class FileCreate(FileBase):
    pass


class FileUpdate(FileBase):
    pass


class FileResponse(FileBase):
    f_id: int

    class Config:
        from_attributes = True


# Базовая схема для бонусов
class BonusBase(BaseModel):
    title: str
    description: Optional[str] = None
    discount_percent: int
    validity_period: Optional[int] = 7  # Период действия бонуса в днях, по умолчанию 7


class BonusCreate(BonusBase):
    pass


class BonusUpdate(BonusBase):
    is_active: Optional[bool] = True  # Поле для активации/деактивации бонуса


class BonusResponse(BonusBase):
    b_id: int
    is_active: bool

    class Config:
        from_attributes = True


class UserBonusBase(BaseModel):
    user_id: int
    bonus_id: int
    issue_date: Optional[datetime] = None
    expiration_date: Optional[datetime] = None
    is_used: bool = False


class UserBonusCreate(UserBonusBase):
    pass


class UserBonusUpdate(BaseModel):
    expiration_date: Optional[datetime]
    is_used: Optional[bool]


class UserBonusResponse(UserBonusBase):
    ub_id: int

    class Config:
        from_attributes = True


# Обновляем forward references для разрешения рекурсивных ссылок
UserResponse.update_forward_refs()
DialogueResponse.update_forward_refs()


# Категории
class CategoryBase(BaseModel):
    name: str
    parent_id: Optional[int] = None


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    parent_id: Optional[int] = None


class CategoryResponse(CategoryBase):
    id: int

    class Config:
        from_attributes = True


# Бренды
class BrandBase(BaseModel):
    name: str


class BrandCreate(BrandBase):
    pass


class BrandUpdate(BaseModel):
    name: Optional[str] = None


class BrandResponse(BrandBase):
    id: int

    class Config:
        from_attributes = True


# Типы атрибутов
class AttributeTypeBase(BaseModel):
    key: str
    label: str
    data_type: str
    allowed_values: Optional[Any] = None
    help_text: Optional[str] = None


class AttributeTypeCreate(AttributeTypeBase):
    pass


class AttributeTypeUpdate(BaseModel):
    label: Optional[str] = None
    data_type: Optional[str] = None
    allowed_values: Optional[Any] = None
    help_text: Optional[str] = None


class AttributeTypeResponse(AttributeTypeBase):
    id: int

    class Config:
        from_attributes = True


# Шаблоны атрибутов
class TemplateItemBase(BaseModel):
    attribute_type_id: int
    position: int = 0
    is_required: bool = True
    config: Optional[Any] = None


class TemplateItemCreate(TemplateItemBase):
    pass


class TemplateItemUpdate(BaseModel):
    position: Optional[int] = None
    is_required: Optional[bool] = None
    config: Optional[Any] = None


class TemplateItemResponse(TemplateItemBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class ModelAttributeTemplateBase(BaseModel):
    name: str
    category_id: Optional[int] = None
    description: Optional[str] = None
    is_active: bool = True


class ModelAttributeTemplateCreate(ModelAttributeTemplateBase):
    items: Optional[List[TemplateItemCreate]] = None


class ModelAttributeTemplateUpdate(BaseModel):
    name: Optional[str] = None
    category_id: Optional[int] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    items: Optional[List[TemplateItemCreate]] = None


class ModelAttributeTemplateResponse(ModelAttributeTemplateBase):
    id: int
    items: List[TemplateItemResponse] = []

    model_config = ConfigDict(from_attributes=True)


# Модели техники
class ModelBase(BaseModel):
    brand_id: int
    category_id: int
    model_name: str
    base_price: Optional[Decimal] = None
    price_list_url: Optional[str] = None
    attributes_template_id: Optional[int] = None

    model_config = ConfigDict(protected_namespaces=())


class ModelCreate(ModelBase):
    pass


class ModelUpdate(BaseModel):
    brand_id: Optional[int] = None
    category_id: Optional[int] = None
    model_name: Optional[str] = None
    base_price: Optional[Decimal] = None
    price_list_url: Optional[str] = None
    attributes_template_id: Optional[int] = None

    model_config = ConfigDict(protected_namespaces=())


class ModelResponse(ModelBase):
    id: int

    class Config:
        from_attributes = True


# Дефекты
class DefectTypeBase(BaseModel):
    name: str
    description: Optional[str] = None


class DefectTypeCreate(DefectTypeBase):
    pass


class DefectTypeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class DefectTypeResponse(DefectTypeBase):
    id: int

    class Config:
        from_attributes = True


class SeverityLevelBase(BaseModel):
    name: str
    adjustment_type: str = "percent"
    value: Decimal = Decimal("0")


class SeverityLevelCreate(SeverityLevelBase):
    pass


class SeverityLevelUpdate(BaseModel):
    name: Optional[str] = None
    adjustment_type: Optional[str] = None
    value: Optional[Decimal] = None


class SeverityLevelResponse(SeverityLevelBase):
    id: int

    class Config:
        from_attributes = True


class AdjustmentRuleBase(BaseModel):
    name: str
    condition: Optional[Any] = None
    adjustment_type: str
    value: Decimal
    priority: int = 0
    note: Optional[str] = None
    is_active: bool = True
    category_id: Optional[int] = None
    model_id: Optional[int] = None
    defect_type_id: Optional[int] = None
    severity_level_id: Optional[int] = None

    model_config = ConfigDict(protected_namespaces=())


class AdjustmentRuleCreate(AdjustmentRuleBase):
    pass


class AdjustmentRuleUpdate(BaseModel):
    name: Optional[str] = None
    condition: Optional[Any] = None
    adjustment_type: Optional[str] = None
    value: Optional[Decimal] = None
    priority: Optional[int] = None
    note: Optional[str] = None
    is_active: Optional[bool] = None
    category_id: Optional[int] = None
    model_id: Optional[int] = None
    defect_type_id: Optional[int] = None
    severity_level_id: Optional[int] = None

    model_config = ConfigDict(protected_namespaces=())


class AdjustmentRuleResponse(AdjustmentRuleBase):
    id: int

    class Config:
        from_attributes = True


# Результаты оценок
class EvaluationBase(BaseModel):
    model_id: int
    inspector_id: Optional[int] = None
    evaluator_role: Optional[str] = None
    attribute_answers: Optional[Any] = None
    defect_report: Optional[Any] = None
    computed_base_price: Optional[Decimal] = None
    total_adjustment: Optional[Decimal] = None
    final_price: Optional[Decimal] = None
    notes: Optional[str] = None

    model_config = ConfigDict(protected_namespaces=())


class EvaluationCreate(EvaluationBase):
    pass


class EvaluationUpdate(BaseModel):
    inspector_id: Optional[int] = None
    evaluator_role: Optional[str] = None
    attribute_answers: Optional[Any] = None
    defect_report: Optional[Any] = None
    computed_base_price: Optional[Decimal] = None
    total_adjustment: Optional[Decimal] = None
    final_price: Optional[Decimal] = None
    notes: Optional[str] = None

    model_config = ConfigDict(protected_namespaces=())


class EvaluationResponse(EvaluationBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Лог изменений
class ChangeLogBase(BaseModel):
    entity_type: str
    entity_id: int
    change_type: str
    payload: Optional[Any] = None
    changed_by: Optional[int] = None


class ChangeLogCreate(ChangeLogBase):
    pass


class ChangeLogResponse(ChangeLogBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
