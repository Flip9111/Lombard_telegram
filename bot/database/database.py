import asyncio

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, BigInteger, Boolean, Text, func, Numeric, JSON, UniqueConstraint, Index
from sqlalchemy.sql import expression
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.orm import sessionmaker

from bot.settings import Env

# Настройка подключения к базе данных
engine_kwargs = {
    "echo": False,
}

if not Env.USE_POSTGRES:
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_async_engine(
    url=str(Env.DATABASE_URL_asyncpg),
    **engine_kwargs,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


# Модель таблицы users
class User(Base):
    __tablename__ = 'users'

    u_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    t_id = Column(BigInteger, nullable=False, unique=True)
    username = Column(String, nullable=True)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=True)
    connection_time = Column(DateTime(timezone=True), nullable=True)
    operations_done = Column(Integer, default=0)
    recent_action = Column(DateTime(timezone=True))
    in_ban = Column(Boolean, default=False)
    role = Column(String, nullable=False, default="user", server_default="user")


    # Связь с диалогами (один пользователь может иметь много диалогов)
    dialogues = relationship('Dialogue', back_populates='user', cascade='all, delete-orphan', lazy='select')
    user_bonuses = relationship('UserBonus', back_populates='user', cascade='all, delete-orphan', lazy='select')
    evaluations_as_operator = relationship(
        'EvaluationSession',
        foreign_keys='EvaluationSession.operator_id',
        back_populates='operator',
        cascade='all, delete-orphan',
        lazy='select'
    )
    evaluations_as_evaluator = relationship(
        'EvaluationSession',
        foreign_keys='EvaluationSession.evaluator_id',
        back_populates='evaluator',
        cascade='all, delete-orphan',
        lazy='select'
    )


# Модель таблицы dialogue
class Dialogue(Base):
    __tablename__ = 'dialogue'

    d_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String, nullable=False)
    topic = Column(String, nullable=True)
    price = Column(Integer, nullable=True)
    thread_id = Column(Integer, nullable=True)
    creation_time = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    history = Column(Text, nullable=True)

    # Связь с пользователем
    user_id = Column(Integer, ForeignKey('users.u_id'), nullable=False)
    user = relationship('User', back_populates='dialogues', lazy='select')


# Модель таблицы shortcuts
class Shortcut(Base):
    __tablename__ = 'shortcuts'

    s_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String, nullable=False)
    topic = Column(String, nullable=True)


class File(Base):
    __tablename__ = 'files'

    f_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    file_id = Column(Text, nullable=False)
    file_type = Column(Text, nullable=False)

# Модель таблицы bonuses (справочник бонусов)
class Bonus(Base):
    __tablename__ = 'bonuses'

    b_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    discount_percent = Column(Integer, nullable=False)
    validity_period = Column(Integer, default=7)  # Время действия бонуса в днях
    is_active = Column(Boolean, nullable=False, default=True)

    # Связь с персональными бонусами
    user_bonuses = relationship('UserBonus', back_populates='bonus', cascade='all, delete-orphan', lazy='select')


# Модель таблицы user_bonuses (персональные бонусы для пользователей)
class UserBonus(Base):
    __tablename__ = 'user_bonuses'

    ub_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.u_id'), nullable=False)
    bonus_id = Column(Integer, ForeignKey('bonuses.b_id'), nullable=False)
    issue_date = Column(DateTime(timezone=True), nullable=False)
    expiration_date = Column(DateTime(timezone=True), nullable=True)
    is_used = Column(Boolean, default=False)

    # Связь с пользователем и бонусом
    user = relationship('User', back_populates='user_bonuses', lazy='select')
    bonus = relationship('Bonus', back_populates='user_bonuses', lazy='select')


class EvaluationSession(Base):
    __tablename__ = 'evaluation_sessions'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    operator_id = Column('cashier_id', Integer, ForeignKey('users.u_id'), nullable=False)
    evaluator_id = Column(Integer, ForeignKey('users.u_id'), nullable=True)
    status = Column(String, nullable=False, default='pending', server_default='pending')
    lot_code = Column(String, nullable=False, unique=True)
    lot_label = Column(String, nullable=False)
    category_id = Column(Integer, ForeignKey('categories.id'), nullable=True)
    brand_id = Column(Integer, ForeignKey('brands.id'), nullable=True)
    model_id = Column(Integer, ForeignKey('models.id'), nullable=True)
    custom_item_name = Column(String, nullable=True)
    restore_requested_by = Column(Integer, ForeignKey('users.u_id'), nullable=True)
    restore_requested_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    operator = relationship('User', foreign_keys=[operator_id], back_populates='evaluations_as_operator', lazy='select')
    evaluator = relationship('User', foreign_keys=[evaluator_id], back_populates='evaluations_as_evaluator', lazy='select')
    restore_requester = relationship('User', foreign_keys=[restore_requested_by], lazy='select')
    category = relationship('Category', lazy='select')
    brand = relationship('Brand', lazy='select')
    model = relationship('Model', lazy='select')
    messages = relationship('EvaluationMessage', back_populates='session', cascade='all, delete-orphan', lazy='select')


class EvaluationMessage(Base):
    __tablename__ = 'evaluation_messages'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey('evaluation_sessions.id'), nullable=False)
    sender_role = Column(String, nullable=False)
    sender_tg_id = Column(BigInteger, nullable=False)
    message_type = Column(String, nullable=False, default='text', server_default='text')
    text = Column(Text, nullable=True)
    file_id = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    session = relationship('EvaluationSession', back_populates='messages', lazy='select')


# ============================================================================
# DEPRECATED / LEGACY MODELS
# These models are kept for backward compatibility with existing databases
# and for EvaluationSession foreign keys.
# The new logic uses JSON templates (ItemTemplate, Device, ItemEvaluation).
# ============================================================================


class Category(Base):
    __tablename__ = 'categories'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    parent_id = Column(Integer, ForeignKey('categories.id'), nullable=True)

    parent = relationship('Category', remote_side=[id], back_populates='children', lazy='select')
    children = relationship('Category', back_populates='parent', cascade='all, delete-orphan', lazy='select')
    models = relationship('Model', back_populates='category', lazy='select')
    attribute_templates = relationship('ModelAttributeTemplate', back_populates='category', lazy='select')
    adjustment_rules = relationship('AdjustmentRule', back_populates='category', lazy='select')

    __table_args__ = (
        UniqueConstraint('name', 'parent_id', name='uq_category_name_parent'),
    )


class Brand(Base):
    __tablename__ = 'brands'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False, unique=True)

    models = relationship('Model', back_populates='brand', lazy='select')


class AttributeType(Base):
    __tablename__ = 'attribute_types'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    key = Column(String, nullable=False, unique=True)
    label = Column(String, nullable=False)
    data_type = Column(String, nullable=False)
    allowed_values = Column(JSON, nullable=True)
    help_text = Column(Text, nullable=True)

    template_items = relationship('ModelAttributeTemplateItem', back_populates='attribute_type', lazy='select')


class ModelAttributeTemplate(Base):
    __tablename__ = 'model_attribute_templates'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    category_id = Column(Integer, ForeignKey('categories.id'), nullable=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default=expression.true())

    category = relationship('Category', back_populates='attribute_templates', lazy='select')
    items = relationship('ModelAttributeTemplateItem', back_populates='template', cascade='all, delete-orphan', lazy='select')
    models = relationship('Model', back_populates='attributes_template', lazy='select')


class ModelAttributeTemplateItem(Base):
    __tablename__ = 'model_attribute_template_items'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    template_id = Column(Integer, ForeignKey('model_attribute_templates.id', ondelete='CASCADE'), nullable=False)
    attribute_type_id = Column(Integer, ForeignKey('attribute_types.id'), nullable=False)
    position = Column(Integer, nullable=False, default=0)
    is_required = Column(Boolean, nullable=False, default=True, server_default=expression.true())
    config = Column(JSON, nullable=True)

    template = relationship('ModelAttributeTemplate', back_populates='items', lazy='select')
    attribute_type = relationship('AttributeType', back_populates='template_items', lazy='select')


class Model(Base):
    __tablename__ = 'models'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    brand_id = Column(Integer, ForeignKey('brands.id'), nullable=False)
    category_id = Column(Integer, ForeignKey('categories.id'), nullable=False)
    model_name = Column(String, nullable=False)
    base_price = Column(Numeric(12, 2), nullable=True)
    price_list_url = Column(String, nullable=True)
    attributes_template_id = Column(Integer, ForeignKey('model_attribute_templates.id'), nullable=True)

    brand = relationship('Brand', back_populates='models', lazy='select')
    category = relationship('Category', back_populates='models', lazy='select')
    attributes_template = relationship('ModelAttributeTemplate', back_populates='models', lazy='select')
    evaluations = relationship('Evaluation', back_populates='model', lazy='select')
    adjustment_rules = relationship('AdjustmentRule', back_populates='model', lazy='select')

    __table_args__ = (
        UniqueConstraint('brand_id', 'model_name', name='uq_model_brand_name'),
    )


class DefectType(Base):
    __tablename__ = 'defect_types'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False, unique=True)
    description = Column(Text, nullable=True)

    rules = relationship('AdjustmentRule', back_populates='defect_type', lazy='select')


class SeverityLevel(Base):
    __tablename__ = 'severity_levels'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False, unique=True)
    adjustment_type = Column(String, nullable=False, default='percent', server_default='percent')
    value = Column(Numeric(6, 2), nullable=False, default=0)

    rules = relationship('AdjustmentRule', back_populates='severity_level', lazy='select')


class AdjustmentRule(Base):
    __tablename__ = 'adjustment_rules'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    condition = Column(JSON, nullable=True)
    adjustment_type = Column(String, nullable=False)
    value = Column(Numeric(8, 2), nullable=False)
    priority = Column(Integer, nullable=False, default=0)
    note = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default=expression.true())
    category_id = Column(Integer, ForeignKey('categories.id'), nullable=True)
    model_id = Column(Integer, ForeignKey('models.id'), nullable=True)
    defect_type_id = Column(Integer, ForeignKey('defect_types.id'), nullable=True)
    severity_level_id = Column(Integer, ForeignKey('severity_levels.id'), nullable=True)

    category = relationship('Category', back_populates='adjustment_rules', lazy='select')
    model = relationship('Model', back_populates='adjustment_rules', lazy='select')
    defect_type = relationship('DefectType', back_populates='rules', lazy='select')
    severity_level = relationship('SeverityLevel', back_populates='rules', lazy='select')


class Evaluation(Base):
    __tablename__ = 'evaluations'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    model_id = Column(Integer, ForeignKey('models.id'), nullable=False)
    inspector_id = Column(Integer, ForeignKey('users.u_id'), nullable=True)
    evaluator_role = Column(String, nullable=True)
    attribute_answers = Column(JSON, nullable=True)
    defect_report = Column(JSON, nullable=True)
    computed_base_price = Column(Numeric(12, 2), nullable=True)
    total_adjustment = Column(Numeric(12, 2), nullable=True)
    final_price = Column(Numeric(12, 2), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    model = relationship('Model', back_populates='evaluations', lazy='select')
    inspector = relationship('User', lazy='select')


class ChangeLog(Base):
    __tablename__ = 'change_logs'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    entity_type = Column(String, nullable=False)
    entity_id = Column(Integer, nullable=False)
    change_type = Column(String, nullable=False)
    payload = Column(JSON, nullable=True)
    changed_by = Column(Integer, ForeignKey('users.u_id'), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user = relationship('User', lazy='select')


# ============================================================================
# Модели для новой системы оценок на основе JSON шаблонов
# ============================================================================


class ItemTemplate(Base):
    """Шаблон товара из JSON файла (*.item.json)"""
    __tablename__ = 'item_templates'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    object_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID из JSON
    schema_version = Column(String(10), nullable=False, default="2.0")
    category_path = Column(String(500), nullable=False)  # Путь категории вида "Техника/Телефоны/iPhone"
    title = Column(String(255), nullable=False)
    is_typical_template = Column(Boolean, nullable=False, default=False)
    
    # JSON данные шаблона (полная структура из файла)
    template_data = Column(JSON, nullable=False)
    
    # Кешированные поля для быстрого доступа
    base_price_rub = Column(Numeric(12, 2), nullable=True)
    model = Column(String(255), nullable=True)
    brand = Column(String(255), nullable=True)
    
    # Метаданные
    file_path = Column(String(500), nullable=True)  # Путь к исходному файлу
    imported_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index('idx_item_template_category_typical', 'category_path', 'is_typical_template'),
    )

    devices = relationship('Device', back_populates='template', lazy='select')
    evaluations = relationship('ItemEvaluation', back_populates='template', lazy='select')


class Device(Base):
    """Конкретное устройство (телефон, ноутбук и т.д.)"""
    __tablename__ = 'devices'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    template_id = Column(Integer, ForeignKey('item_templates.id'), nullable=False)
    template_object_id = Column(String(36), nullable=False, index=True)  # UUID шаблона для быстрого поиска
    category_path = Column(String(500), nullable=False)
    title = Column(String(255), nullable=False)
    serial_or_imei = Column(String(100), nullable=True)
    
    # Дополнительные данные устройства (если отличаются от шаблона)
    device_data = Column(JSON, nullable=True)
    
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    template = relationship('ItemTemplate', back_populates='devices', lazy='select')
    evaluations = relationship('ItemEvaluation', back_populates='device', lazy='select', cascade='all, delete-orphan')


class ItemEvaluation(Base):
    """Готовая оценка конкретного устройства по JSON шаблону"""
    __tablename__ = 'item_evaluations'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    device_id = Column(Integer, ForeignKey('devices.id'), nullable=False)
    template_id = Column(Integer, ForeignKey('item_templates.id'), nullable=False)
    template_object_id = Column(String(36), nullable=False, index=True)
    
    evaluator_id = Column(Integer, ForeignKey('users.u_id'), nullable=True)
    
    # Статус оценки: 'completed' - завершена успешно, 'cancelled' - отменена, 'rejected' - отклонена
    status = Column(String(20), nullable=False, default='completed', server_default='completed')
    
    # Причина отмены или отклонения (заполняется если status != 'completed')
    cancellation_reason = Column(Text, nullable=True)
    
    # Цены
    base_price_rub = Column(Numeric(12, 2), nullable=False)
    final_price_rub = Column(Numeric(12, 2), nullable=False)
    total_percent = Column(Numeric(6, 2), nullable=False, default=0)
    total_fixed = Column(Numeric(12, 2), nullable=False, default=0)
    
    # Полный снимок результата оценки (defect_tabs с выбранными вариантами)
    raw_result_json = Column(JSON, nullable=False)
    
    # Дополнительные данные
    notes = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    device = relationship('Device', back_populates='evaluations', lazy='select')
    template = relationship('ItemTemplate', back_populates='evaluations', lazy='select')
    evaluator = relationship('User', lazy='select')

    __table_args__ = (
        Index('idx_item_evaluation_template_object', 'template_object_id'),
        Index('idx_item_evaluation_created', 'created_at'),
    )


class TemplateStats(Base):
    """Статистика по шаблонам для усредненных данных"""
    __tablename__ = 'template_stats'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    template_object_id = Column(String(36), nullable=False, unique=True, index=True)
    
    # Статистика цен
    avg_final_price_rub = Column(Numeric(12, 2), nullable=True)
    median_final_price_rub = Column(Numeric(12, 2), nullable=True)
    count_evaluations = Column(Integer, nullable=False, default=0)
    
    # Рекомендации
    recommended_base_price_rub = Column(Numeric(12, 2), nullable=True)
    
    # Частые варианты выбора (JSON: {item_id: {option_id: count}})
    common_options_json = Column(JSON, nullable=True)
    
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


async def init_db():
    """
    Инициализация БД: создает таблицы, если их нет.
    НЕ удаляет существующие таблицы и данные!
    """
    async with engine.begin() as conn:
        # Создаем таблицы только если их нет (не удаляем существующие!)
        await conn.run_sync(Base.metadata.create_all)


if __name__ == "__main__":
    asyncio.run(init_db())
