# Intilaq-Ai Manual Metrics Plan

## الهدف

تغطية Metrics المرتبطة بسلوك Intilaq-Ai نفسه، والتي لا يمكن لـ Redis/PostgreSQL/MongoDB exporters استنتاجها.

المسار الموحد:

```text
Application / Worker / Stream observer
        -> OpenTelemetry SDK
        -> OpenTelemetry Collector
        -> Prometheus
        -> Grafana dashboards + Prometheus alert rules
```

## ما تم إنجازه

- OpenTelemetry Collector يستقبل Metrics عبر OTLP ويعرضها لـ Prometheus.
- Prometheus وGrafana datasource يعملان.
- Redis exporter يعمل.
- PostgreSQL exporter يعمل.
- MongoDB exporter يعمل.
- FastAPI HTTP metrics:
  - request count
  - request duration
  - active requests
- Worker metrics في Document وNotification وSpeech-to-Text:
  - processed
  - failed
  - processing duration
  - retried
  - dead-lettered
- Outbox metrics الأساسية مضافة إلى `OutboxScheduler` وMongo outbox repository:
  - pending
  - oldest age
  - retrying
  - published
  - failed
  - publish duration
  - retries
  - batch size
  - failed batches
- Redis Streams observer مركزي مضاف إلى FastAPI lifecycle:
  - stream length
  - pending messages
  - consumer lag
  - consumer count
  - DLQ length
- Idempotency metrics مضافة إلى handlers والخدمات الثلاث:
  - `intilaq.idempotency.checks`
  - `intilaq.idempotency.duplicates`
  - `intilaq.idempotency.conflicts`
  - نتائج `miss|hit|completed|conflict`
- Business workflow metrics مضافة إلى workers:
  - `document_generation`
  - `email_invitation`
  - `password_reset_email`
  - `email_verification_code`
  - `audio_transcription`
  - `started`, `completed`, `failed`, و`duration`
- Domain failure metrics مضافة إلى workers:
  - `intilaq.domain.failures`
  - `document_processing`
  - `email_delivery`
  - `transcription`

## قواعد مشتركة

### Naming

نستخدم أسماء OpenTelemetry منطقية بنمط النقاط، وتحوّلها Prometheus إلى underscores:

```text
intilaq.workflow.completed
intilaq.worker.events
intilaq.outbox.pending
```

### Labels المسموحة

نستخدم labels محدودة وثابتة:

```text
service
workflow
operation
event_name
stream
consumer_group
status
result
failure_type
```

لا نضع في labels:

```text
user_id
email
request_id
correlation_id
idempotency_key
message_id
trace_id
```

هذه القيم تسبب cardinality عالية وتبقى في Traces/Logs بدل Metrics.

## الأولوية 1 — تثبيت Worker Metrics

### الهدف

توحيد Metrics بين الخدمات الثلاث وربطها بمسار Redis Streams الحقيقي.

### Metrics

```text
intilaq.worker.events
intilaq.worker.processing.duration
intilaq.worker.retries
intilaq.worker.dead_lettered
intilaq.worker.inflight
```

Labels:

```text
service
stream
event_name
result=processed|failed|retried|dead_lettered
```

### مكان التنفيذ

- `document_service/consumer.py`
- `notification_service/consumer.py`
- `speech_to_text_service/consumer.py`
- `infra/stream_client.py` عند retry وDLQ

### Acceptance criteria

- كل رسالة تنتج نتيجة واحدة واضحة.
- retry وDLQ يظهران كCounters منفصلة.
- لا توجد labels تحتوي على IDs.
- اختبار unit لكل نتيجة: processed, failed, retry, DLQ.

## الأولوية 2 — Outbox Metrics

الـ Outbox الحالي يستخدم MongoDB عبر:

```text
backend/data_access/mongo/event_outbox/event_outbox_repository.py
backend/core/background/outbox_scheduler.py
```

### Metrics الحالية

```text
intilaq.outbox.pending
intilaq.outbox.oldest.age.seconds
intilaq.outbox.retrying
intilaq.outbox.published
intilaq.outbox.failed
```

### Metrics المطلوب استكمالها

```text
intilaq.outbox.publish.duration
intilaq.outbox.retries
intilaq.outbox.batch.size
intilaq.outbox.batch.failed
```

Labels:

```text
service
event_name
result=published|failed
```

### قواعد القياس

- `pending`: عدد الأحداث التي تنتظر النشر.
- `oldest.age`: عمر أقدم حدث pending.
- `published`: يزيد بعد نجاح النشر و`mark_published`.
- `failed`: يزيد بعد فشل محاولة النشر.
- `retries`: يزيد عندما تكون `attempt_count > 0` أو عند إعادة المحاولة فعليًا.
- `publish.duration`: مدة النشر من بداية publisher إلى نجاحه أو فشله.

### Acceptance criteria

- إدخال Outbox تجريبي يظهر في `pending`.
- نجاح publisher يزيد `published` ويزيل السجل من pending.
- فشل publisher يزيد `failed` و`retries`.
- عمر أقدم سجل يظهر بالثواني.

## الأولوية 3 — Redis Streams Semantics

Redis exporter يعطي صحة Redis العامة، لكنه لا يعرف منطق Streams الخاص بالمشروع. نضيف مراقبًا واحدًا مركزيًا، وليس polling مكررًا من كل worker.

### Metrics

```text
intilaq.redis.stream.length
intilaq.redis.stream.pending
intilaq.redis.stream.consumer_lag
intilaq.redis.stream.consumers
intilaq.redis.stream.dlq
```

Labels:

```text
stream
consumer_group
```

### المصدر

مراقب دوري يستخدم Redis commands:

```text
XLEN
XINFO GROUPS
XPENDING
```

Streams الحالية يجب قراءتها من settings بدل كتابة أسماء جديدة يدويًا:

```text
REDIS_STREAM_AI
redis_stream_notification
redis_stream_document
```

### Acceptance criteria

- تظهر أطوال streams لكل stream.
- يظهر pending لكل consumer group.
- يظهر lag للمجموعات التي يدعمها Redis.
- توقف consumer يؤدي إلى ارتفاع pending/lag.
- لا يتم إنشاء metric لكل consumer ID؛ نستخدم stream وgroup فقط.

## الأولوية 4 — Idempotency Metrics

يتم القياس عند نقاط check/claim/mark داخل handlers وrepositories، وليس عند إنشاء الـ ID نفسه.

### Metrics

```text
intilaq.idempotency.checks
intilaq.idempotency.duplicates
intilaq.idempotency.claims
intilaq.idempotency.conflicts
intilaq.idempotency.claim.duration
```

Labels:

```text
service
operation
result=miss|hit|acquired|rejected|conflict|completed
```

### أماكن التنفيذ

- `DocumentHandler`
- `NotificationHandler`
- `SpeechHandler`
- processed event repositories
- Redis claim helpers إن وجدت

### الحالة الحالية

تم تنفيذ check/duplicate/conflict في الـ handlers الثلاثة، مع منع تسجيل `idempotency_key` في labels. لا يوجد حاليًا Redis claim helper أو مسار claim مستقل داخل المشروع؛ لذلك تبقى metrics الخاصة بـ `claims` و`claim.duration` غير مفعّلة حتى يظهر هذا المسار في الكود.

### Acceptance criteria

- Duplicate event يزيد `duplicates`.
- Claim ناجح وفاشل يظهران منفصلين.
- لا يتم وضع `idempotency_key` في label.
- يمكن ربط Metric بالـ Trace من خلال Exemplars إن تم تفعيلها لاحقًا.

## الأولوية 5 — Business Workflows

نقيس workflow كاملًا من boundary واضح إلى boundary واضح، وليس كل دالة داخلية.

### Workflows المقترحة

```text
cv_export
cv_generation
audio_transcription
document_generation
interview_answer_processing
email_invitation
email_verification_code
password_reset_email
```

### Metrics

```text
intilaq.workflow.started
intilaq.workflow.completed
intilaq.workflow.failed
intilaq.workflow.duration
```

Labels:

```text
workflow
result=success|failure
failure_type
```

### أماكن التنفيذ

- use cases
- workflow orchestrators
- publishers عند بداية workflow فقط إذا لم يوجد use-case boundary

### الحالة الحالية

تم تنفيذ قياس workflow عند حدود معالجة الرسائل في workers الثلاثة. أسماء workflows ثابتة ومحدودة، ولا يتم استخدام event IDs أو user IDs كـ labels. قياس الـ API-level workflows الكاملة مثل إنشاء المقابلة وتصدير CV يبقى خطوة لاحقة عندما نحدد حدود use-case النهائية لكل workflow.

### Acceptance criteria

- كل workflow له بداية ونهاية قابلة للقياس.
- الفشل لا ينتج عدادًا مزدوجًا من controller وworker.
- `failure_type` محدود بقائمة ثابتة.

## الأولوية 6 — Domain Failures

نستخدم Metrics للفشل المصنف، ونستخدم Logs/Traces للتفاصيل.

### Metrics

```text
intilaq.domain.failures
intilaq.domain.operation.duration
```

Labels:

```text
service
operation
failure_type
```

### failure_type المسموحة

```text
validation
not_found
storage
database_timeout
dependency_timeout
redis
transcription
rendering
email
serialization
unknown
```

### أمثلة

```text
transcription failure
PDF rendering failure
email delivery failure
MongoDB timeout
Redis publish failure
```

### الحالة الحالية

تم تنفيذ التصنيف عند حدود فشل الـ workers:

```text
document_processing
email_delivery
transcription
```

التفاصيل لا تُرسل إلى Metrics؛ تبقى في Logs وTraces.

### Acceptance criteria

- كل exception boundary يحول الخطأ إلى تصنيف منخفض cardinality.
- التفاصيل الكاملة تذهب إلى Logs وTraces.
- لا نضع رسالة exception الخام في label.

## Dashboards بعد اكتمال Metrics — مكتمل جزئيًا

تمت إضافة Grafana provisioning وDashboardين فعليين:

```text
Intilaq-Ai - Service Overview
Intilaq-Ai - Queues and Reliability
```

المحتوى المغطى:

- Service RED: request rate, 5xx rate, p95 duration
- Workers: outcomes, retry, DLQ, duration
- Outbox: pending, oldest age, publish/failure rate
- Redis Streams: length, pending, lag, DLQ, collection errors
- Business Workflows: completion rate, duration, domain failures
- Idempotency: duplicates and conflicts
- Infrastructure: exporter target health

Dashboards موجودة في:

```text
backend/core/observability/grafana/provisioning/dashboards/
```


## Alerts بعد اكتمال القياس

- Outbox oldest age أعلى من الحد.
- Outbox pending يتزايد باستمرار.
- Worker failure rate مرتفع.
- DLQ messages أكبر من صفر.
- Redis consumer lag مرتفع.
- Idempotency duplicate rate غير طبيعي.
- Workflow failure rate مرتفع.
- Transcription/PDF/email failures متكررة.

## ترتيب التنفيذ النهائي

1. تثبيت Worker retry/DLQ Metrics — مكتمل.
2. استكمال Outbox duration/retry/batch Metrics — مكتمل.
3. بناء Redis Streams observer — مكتمل.
4. إضافة Idempotency Metrics — مكتمل.
5. إضافة Business Workflow Metrics — مكتمل.
6. إضافة Domain Failure classification — مكتمل.
7. بناء Dashboards — مكتمل جزئيًا؛ Dashboardان جاهزان.
8. بناء Prometheus rules وAlertmanager.
9. إضافة integration tests لمسار Metrics كاملًا.
