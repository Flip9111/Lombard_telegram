# Руководство по логам AI-запросов

## Описание

Все запросы и ответы от AI (Perplexity и DeepSeek) логируются в файл логов для последующего аудита и отладки.

## Типы логов

### 1. Запрос к AI

**Префикс:** `[AI_QUERY]`

**Формат:**
```
[AI_QUERY] USER_ID={user_id} | MODEL={model_name} | ATTRS_COUNT={count} | OCR_LENGTH={length}
```

**Пример (Perplexity):**
```
2025-11-19 19:30:15.123 | INFO | [AI_QUERY] USER_ID=616538366 | MODEL=perplexity/sonar-pro | ATTRS_COUNT=6
```

**Пример (DeepSeek):**
```
2025-11-19 19:30:15.123 | INFO | [AI_QUERY] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | ATTRS_COUNT=6 | OCR_LENGTH=1234
```

---

### 2. Промпт для AI

**Префикс:** `[AI_QUERY_PROMPT]`

**Формат:**
```
[AI_QUERY_PROMPT] USER_ID={user_id} | PROMPT: {first_500_chars}...
```

**Пример:**
```
2025-11-19 19:30:15.123 | INFO | [AI_QUERY_PROMPT] USER_ID=616538366 | PROMPT: Проанализируй фото товара и заполни следующие атрибуты. Верни ответ ТОЛЬКО в формате JSON...
```

---

### 3. OCR результат (только для DeepSeek)

**Префикс:** `[OCR_RESULT]` и `[OCR_TEXT_FULL]`

**Формат:**
```
[OCR_RESULT] USER_ID={user_id} | TEXT_LENGTH={length}
[OCR_TEXT_FULL] USER_ID={user_id} | TEXT: {full_recognized_text}
```

**Пример:**
```
2025-11-19 19:30:20.456 | INFO | [OCR_RESULT] USER_ID=616538366 | TEXT_LENGTH=245
2025-11-19 19:30:20.456 | INFO | [OCR_TEXT_FULL] USER_ID=616538366 | TEXT: iPhone 13 Pro 256GB Space Gray IMEI: 123456789012345 SN: F1234567890...
```

---

### 4. Ответ от AI

**Префикс:** `[AI_RESPONSE]` и `[AI_RESPONSE_FULL]`

**Формат:**
```
[AI_RESPONSE] USER_ID={user_id} | MODEL={model_name} | RESPONSE_LENGTH={length}
[AI_RESPONSE_FULL] USER_ID={user_id} | RESPONSE: {full_ai_response}
```

**Пример:**
```
2025-11-19 19:30:25.789 | INFO | [AI_RESPONSE] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | RESPONSE_LENGTH=512
2025-11-19 19:30:25.789 | INFO | [AI_RESPONSE_FULL] USER_ID=616538366 | RESPONSE: {"attributes": {"Модель": "iPhone 13 Pro", "Объем памяти": "256GB", "Цвет": "Space Gray"...}}
```

---

### 5. Результат заполнения

**Префикс:** `[AI_FILL_RESULT]` и `[AI_FILL_ATTR]`

**Формат:**
```
[AI_FILL_RESULT] USER_ID={user_id} | MODEL={model_name} | FILLED_ATTRS={count}
[AI_FILL_ATTR] USER_ID={user_id} | ATTR='{attr_name}' | VALUE='{attr_value}'
```

**Пример:**
```
2025-11-19 19:30:26.123 | INFO | [AI_FILL_RESULT] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | FILLED_ATTRS=5
2025-11-19 19:30:26.124 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Модель' | VALUE='iPhone 13 Pro'
2025-11-19 19:30:26.125 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Объем памяти' | VALUE='256GB'
2025-11-19 19:30:26.126 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='IMEI' | VALUE='123456789012345'
2025-11-19 19:30:26.127 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Цвет' | VALUE='Space Gray'
2025-11-19 19:30:26.128 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Дата покупки' | VALUE='2023-05-15'
```

---

### 6. Ошибки парсинга

**Префикс:** `[AI_PARSE_ERROR]`, `[AI_PARSE_ERROR_RESPONSE]`, `[AI_PARSE_ERROR_OCR_TEXT]`

**Формат:**
```
[AI_PARSE_ERROR] USER_ID={user_id} | MODEL={model_name} | ERROR={error_message}
[AI_PARSE_ERROR_RESPONSE] USER_ID={user_id} | RESPONSE: {full_ai_response}
[AI_PARSE_ERROR_OCR_TEXT] USER_ID={user_id} | OCR_TEXT: {recognized_text}  (только для DeepSeek)
```

**Пример:**
```
2025-11-19 19:30:26.789 | ERROR | [AI_PARSE_ERROR] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | ERROR=Expecting value: line 1 column 1 (char 0)
2025-11-19 19:30:26.789 | ERROR | [AI_PARSE_ERROR_RESPONSE] USER_ID=616538366 | RESPONSE: К сожалению, я не могу определить...
2025-11-19 19:30:26.790 | ERROR | [AI_PARSE_ERROR_OCR_TEXT] USER_ID=616538366 | OCR_TEXT: iPhone 13 Pro...
```

---

### 7. Ошибки API

**Префикс:** `[AI_RESPONSE_ERROR]`

**Формат:**
```
[AI_RESPONSE_ERROR] USER_ID={user_id} | UNEXPECTED_FORMAT: {response}
```

**Пример:**
```
2025-11-19 19:30:26.789 | WARNING | [AI_RESPONSE_ERROR] USER_ID=616538366 | UNEXPECTED_FORMAT: {"error": "Invalid request"}
```

---

## Как искать информацию в логах

### 1. Найти все запросы пользователя

```bash
grep "USER_ID=616538366" logs.log
```

### 2. Найти конкретный запрос к AI

```bash
grep "[AI_QUERY]" logs.log | grep "USER_ID=616538366"
```

### 3. Найти промпт пользователя

```bash
grep "[AI_QUERY_PROMPT]" logs.log | grep "USER_ID=616538366"
```

### 4. Найти распознанный текст (OCR)

```bash
grep "[OCR_TEXT_FULL]" logs.log | grep "USER_ID=616538366"
```

### 5. Найти ответ AI

```bash
grep "[AI_RESPONSE_FULL]" logs.log | grep "USER_ID=616538366"
```

### 6. Найти заполненные атрибуты

```bash
grep "[AI_FILL_ATTR]" logs.log | grep "USER_ID=616538366"
```

### 7. Найти все ошибки парсинга

```bash
grep "[AI_PARSE_ERROR]" logs.log
```

### 8. Найти все запросы к конкретной модели

**Perplexity:**
```bash
grep "MODEL=perplexity/" logs.log
```

**DeepSeek:**
```bash
grep "MODEL=deepseek/" logs.log
```

### 9. Найти цепочку: запрос → ответ → результат

```bash
grep -A 50 "\[AI_QUERY\] USER_ID=616538366" logs.log | grep -E "\[AI_QUERY\]|\[AI_QUERY_PROMPT\]|\[AI_RESPONSE\]|\[AI_FILL_ATTR\]"
```

---

## Полный пример цепочки логов

```
2025-11-19 19:30:15.123 | INFO | [AI_QUERY] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | ATTRS_COUNT=6 | OCR_LENGTH=245
2025-11-19 19:30:15.124 | INFO | [AI_QUERY_PROMPT] USER_ID=616538366 | PROMPT: Проанализируй распознанный текст с фото товара...
2025-11-19 19:30:20.456 | INFO | [OCR_RESULT] USER_ID=616538366 | TEXT_LENGTH=245
2025-11-19 19:30:20.456 | INFO | [OCR_TEXT_FULL] USER_ID=616538366 | TEXT: iPhone 13 Pro 256GB Space Gray IMEI: 123456789012345...
2025-11-19 19:30:25.789 | INFO | [AI_RESPONSE] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | RESPONSE_LENGTH=512
2025-11-19 19:30:25.789 | INFO | [AI_RESPONSE_FULL] USER_ID=616538366 | RESPONSE: {"attributes": {"Модель": "iPhone 13 Pro"...}}
2025-11-19 19:30:26.123 | INFO | [AI_FILL_RESULT] USER_ID=616538366 | MODEL=deepseek/deepseek-chat | FILLED_ATTRS=5
2025-11-19 19:30:26.124 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Модель' | VALUE='iPhone 13 Pro'
2025-11-19 19:30:26.125 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Объем памяти' | VALUE='256GB'
2025-11-19 19:30:26.126 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='IMEI' | VALUE='123456789012345'
2025-11-19 19:30:26.127 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Цвет' | VALUE='Space Gray'
2025-11-19 19:30:26.128 | INFO | [AI_FILL_ATTR] USER_ID=616538366 | ATTR='Дата покупки' | VALUE='2023-05-15'
```

---

## Файл логов

По умолчанию логи пишутся в:
- **Windows:** `bot/database/log.log`
- **Linux/Mac:** `bot/database/log.log`

Или смотрите настройки `loguru` в `bot/settings.py`

