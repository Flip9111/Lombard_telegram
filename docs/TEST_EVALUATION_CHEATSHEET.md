# 🧪 Тестовая оценка — Шпаргалка

> Быстрая памятка для запуска тестовой оценки

---

## ⚡ Самое важное

### Включить

```env
SEED_TEST_EVALUATION=1
TEST_EVALUATOR_TG_ID=ваш_telegram_id
```

### Выключить

```env
SEED_TEST_EVALUATION=0
```

или удалить/закомментировать эти строки.

---

## 📋 Чек-лист запуска

- [ ] В БД есть оператор (`role = 'operator'`)
- [ ] У вас есть роль оценщика (`role = 'evaluator'`)
- [ ] Указан правильный `TEST_EVALUATOR_TG_ID`
- [ ] Флаг `SEED_TEST_EVALUATION=1` установлен
- [ ] Перезапущен бот

---

## 🔍 Узнать свой Telegram ID

[@userinfobot](https://t.me/userinfobot) → `/start`

---

## 🛠️ SQL команды

### Установить роль оценщика

```sql
UPDATE users SET role = 'evaluator' WHERE t_id = 123456789;
```

### Создать тестового оператора

```sql
INSERT INTO users (t_id, first_name, role) 
VALUES (999999999, 'Test Operator', 'operator');
```

### Очистить тестовые оценки

```sql
DELETE FROM evaluation_messages WHERE session_id IN (
    SELECT id FROM evaluation_sessions WHERE lot_code LIKE 'TEST-%'
);
DELETE FROM evaluation_sessions WHERE lot_code LIKE 'TEST-%';
```

### Проверить статус оценки

```sql
SELECT id, lot_code, status, created_at 
FROM evaluation_sessions 
WHERE lot_code LIKE 'TEST-%'
ORDER BY created_at DESC;
```

---

## 🔥 Быстрые команды

### Запуск с тестом

```bash
# В .env добавить:
echo "SEED_TEST_EVALUATION=1" >> .env
echo "TEST_EVALUATOR_TG_ID=123456789" >> .env

# Запустить
python run.py
```

### Проверка логов

```bash
# Искать строки:
grep "[SEED]" logs/bot.log
```

---

## 📖 Документация

- 🚀 **2 минуты**: [QUICK_START_TESTING.md](QUICK_START_TESTING.md)
- 📖 **10 минут**: [docs/test_evaluation_setup.md](docs/test_evaluation_setup.md)

---

## ❓ Не работает?

### Не приходит сообщение

```bash
# Проверьте логи
grep "\[SEED\]" logs/*.log

# Проверьте роль
psql -c "SELECT t_id, role FROM users WHERE t_id = 123456789;"

# Проверьте флаг
grep "SEED_TEST_EVALUATION" .env
```

### Интерфейс пустой

```sql
-- Должно быть сообщение с [EVALUATION_DATA]
SELECT COUNT(*) FROM evaluation_messages 
WHERE text LIKE '[EVALUATION_DATA]%'
  AND session_id IN (SELECT id FROM evaluation_sessions WHERE lot_code LIKE 'TEST-%');
```

Если 0 — удалите оценку и пересоздайте:

```sql
DELETE FROM evaluation_sessions WHERE lot_code LIKE 'TEST-%';
```

---

## ⚠️ ВАЖНО

**Продакшен**: Обязательно выключите `SEED_TEST_EVALUATION` в production!

---

**Готово!** Теперь у вас есть быстрая шпаргалка под рукой. 🎉

