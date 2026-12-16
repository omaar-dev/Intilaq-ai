# Intilaq-Ai Metrics Catalog for Manual Grafana Dashboards

> هذا الملف هو المرجع العملي لبناء Dashboards يدويًا في Grafana.
> جميع الاستعلامات مكتوبة بأسماء Prometheus بعد تحويل أسماء OpenTelemetry من النقاط إلى underscores.

## 1. مسار البيانات

```text
FastAPI / Workers / Outbox / Redis observer
        -> OpenTelemetry SDK
        -> OpenTelemetry Collector :4317/:4318
        -> Prometheus :9090
        -> Grafana :3000
```

Metrics الخاصة بالبزنس والتطبيق تأتي من الكود، بينما Metrics الخاصة بصحة Redis/PostgreSQL/MongoDB تأتي من Exporters.

## 2. قواعد عامة لـ Grafana وPromQL

### نافذة الزمن

معظم لوحات الـ rate تستخدم نافذة 5 دقائق:

```promql
[5m]
```

### Rate للـ Counter

```promql
rate(metric_total[5m])
```

### معدل العمليات الكلي

```promql
sum(rate(metric_total[5m]))
```

### معدل الفشل كنسبة مئوية

```promql
100 * sum(rate(metric_total{status=~"failed|dead_lettered"}[5m]))
  / clamp_min(sum(rate(metric_total[5m])), 1)
```

### متوسط زمن Histogram

```promql
sum(rate(metric_sum[5m]))
/
clamp_min(sum(rate(metric_count[5m])), 1)
```

### p95 لـ Histogram

```promql
histogram_quantile(
  0.95,
  sum(rate(metric_bucket[5m])) by (le)
)
```

### أهم إعدادات Grafana

- Rate وThroughput: Unit = `ops/sec` أو `reqps`.
- Duration: Unit = `milliseconds` أو `seconds` حسب الـ metric.
- Counts وBacklog: Unit = `short`.
- Percentages: Unit = `percent (0-100)`.
- استخدم `Legend` فقط مع labels منخفضة cardinality.
- لا تستخدم `message_id`, `user_id`, `email`, `request_id`, `trace_id`, `idempotency_key` أو `interview_token` كـ variables أو labels.

---

# 3. Service RED Metrics

## 3.1 HTTP Request Count

### الاسم

```text
intilaq_http_requests_total
```

### النوع

Counter.

### labels

```text
http_request_method
http_route
http_response_status_code
```

### المعنى

عدد طلبات HTTP التي عالجتها FastAPI.

### Request Rate

```promql
sum(rate(intilaq_http_requests_total[5m]))
```

### Rate حسب Route

```promql
sum(rate(intilaq_http_requests_total[5m])) by (http_route)
```

### Rate حسب Method وStatus

```promql
sum(rate(intilaq_http_requests_total[5m])) by (
  http_request_method,
  http_response_status_code
)
```

## 3.2 HTTP Error Rate

```promql
100 *
(
  sum(rate(intilaq_http_requests_total{http_response_status_code=~"5.."}[5m]))
  /
  clamp_min(sum(rate(intilaq_http_requests_total[5m])), 1)
)
```

### 4xx Rate

```promql
sum(rate(intilaq_http_requests_total{http_response_status_code=~"4.."}[5m]))
```

### 5xx Rate

```promql
sum(rate(intilaq_http_requests_total{http_response_status_code=~"5.."}[5m]))
```

## 3.3 HTTP Request Duration

### الاسم

```text
intilaq_http_request_duration_milliseconds
```

### النوع

Histogram.

### p50

```promql
histogram_quantile(
  0.50,
  sum(rate(intilaq_http_request_duration_milliseconds_bucket[5m])) by (le)
)
```

### p95

```promql
histogram_quantile(
  0.95,
  sum(rate(intilaq_http_request_duration_milliseconds_bucket[5m])) by (le)
)
```

### p99 حسب Route

```promql
histogram_quantile(
  0.99,
  sum(rate(intilaq_http_request_duration_milliseconds_bucket[5m])) by (le, http_route)
)
```

## 3.4 Active HTTP Requests

### الاسم

```text
intilaq_http_requests_active
```

### النوع

UpDownCounter يعرض عدد الطلبات الموجودة حاليًا.

### الاستعلام

```promql
sum(intilaq_http_requests_active)
```

---

# 4. Worker Metrics

الخدمات التي تصدر هذه Metrics:

```text
Document Service
Notification Service
Speech-to-Text Service
```

## 4.1 Worker Events

### الاسم

```text
intilaq_events_total
```

### النوع

Counter.

### labels

```text
service
event_name
status
```

### القيم المهمة لـ status

```text
processed
failed
retried
dead_lettered
```

### Processed Rate

```promql
sum(rate(intilaq_events_total{status="processed"}[5m])) by (service)
```

### Failed Rate

```promql
sum(rate(intilaq_events_total{status="failed"}[5m])) by (service)
```

### Retry Rate

```promql
sum(rate(intilaq_events_total{status="retried"}[5m])) by (service)
```

### Dead Letter Rate

```promql
sum(rate(intilaq_events_total{status="dead_lettered"}[5m])) by (service)
```

### Worker Failure Percentage

```promql
100 *
(
  sum(rate(intilaq_events_total{status=~"failed|dead_lettered"}[5m])) by (service)
  /
  clamp_min(sum(rate(intilaq_events_total[5m])) by (service), 1)
)
```

### كل الحالات في Panel واحد

```promql
sum(rate(intilaq_events_total[5m])) by (service, status)
```

## 4.2 Worker Processing Duration

### الاسم

```text
intilaq_event_processing_duration_milliseconds
```

### النوع

Histogram.

### Average Processing Duration

```promql
sum(rate(intilaq_event_processing_duration_milliseconds_sum[5m])) by (service)
/
clamp_min(
  sum(rate(intilaq_event_processing_duration_milliseconds_count[5m])) by (service),
  1
)
```

### p95 Processing Duration

```promql
histogram_quantile(
  0.95,
  sum(rate(intilaq_event_processing_duration_milliseconds_bucket[5m])) by (le, service)
)
```

---

# 5. Outbox Metrics

المالك: `OutboxScheduler` وMongoDB Outbox Repository.

> ملاحظة مهمة: `pending`, `oldest_age` و`retrying` تمثل snapshots مطلقة، ويتم تحديثها داخليًا كـ delta على UpDownCounter حتى تظهر في Prometheus كقيمة حالية. لا تستخدم `rate()` معها.

## 5.1 Pending Events

### الاسم

```text
intilaq_outbox_pending
```

### الاستعلام

```promql
sum(intilaq_outbox_pending)
```

### حسب Service

```promql
sum(intilaq_outbox_pending) by (service)
```

### تفسير

- قيمة صفر: لا يوجد backlog.
- قيمة متزايدة باستمرار: Publisher لا يواكب معدل إنشاء الأحداث.
- قيمة مرتفعة مع فشل في النشر: راجع broker أو publisher.

## 5.2 Oldest Pending Age

### الاسم

```text
intilaq_outbox_oldest_age
```

### الوحدة

Seconds.

### الاستعلام

```promql
max(intilaq_outbox_oldest_age)
```

### Alert candidate

```promql
max(intilaq_outbox_oldest_age) > 300
```

## 5.3 Retrying Outbox Events

### الاسم

```text
intilaq_outbox_retrying
```

### الاستعلام

```promql
sum(intilaq_outbox_retrying)
```

## 5.4 Published Events

### الاسم

```text
intilaq_outbox_published_total
```

### labels

```text
service
event_name
```

### Publish Rate

```promql
sum(rate(intilaq_outbox_published_total[5m])) by (service)
```

### Publish Rate حسب Event

```promql
sum(rate(intilaq_outbox_published_total[5m])) by (event_name)
```

## 5.5 Failed Publish Attempts

### الاسم

```text
intilaq_outbox_failed_total
```

### Failed Publish Rate

```promql
sum(rate(intilaq_outbox_failed_total[5m])) by (service)
```

## 5.6 Outbox Retry Counter

### الاسم

```text
intilaq_outbox_retries_total
```

### الاستعلام

```promql
sum(rate(intilaq_outbox_retries_total[5m])) by (service)
```

## 5.7 Publish Duration

### الاسم

```text
intilaq_outbox_publish_duration_milliseconds
```

### labels

```text
service
event_name
result=published|failed
```

### p95

```promql
histogram_quantile(
  0.95,
  sum(rate(intilaq_outbox_publish_duration_milliseconds_bucket[5m])) by (le, result)
)
```

## 5.8 Batch Size

### الاسم

```text
intilaq_outbox_batch_size
```

### Average Batch Size

```promql
sum(rate(intilaq_outbox_batch_size_sum[5m]))
/
clamp_min(sum(rate(intilaq_outbox_batch_size_count[5m])), 1)
```

### p95 Batch Size

```promql
histogram_quantile(
  0.95,
  sum(rate(intilaq_outbox_batch_size_bucket[5m])) by (le)
)
```

## 5.9 Failed Batches

### الاسم

```text
intilaq_outbox_batch_failed_total
```

### الاستعلام

```promql
sum(rate(intilaq_outbox_batch_failed_total[5m]))
```

---

# 6. Redis Streams Semantics

المراقب المركزي يستخدم:

```text
XLEN
XINFO GROUPS
XPENDING
XINFO CONSUMERS
```

### labels المشتركة

```text
stream
consumer_group
```

## 6.1 Stream Length

### الاسم

```text
intilaq_redis_stream_length
```

### الاستعلام

```promql
sum(intilaq_redis_stream_length) by (stream)
```

## 6.2 Pending Messages

### الاسم

```text
intilaq_redis_stream_pending
```

### الاستعلام

```promql
sum(intilaq_redis_stream_pending) by (stream, consumer_group)
```

### Alert candidate

```promql
sum(intilaq_redis_stream_pending) by (stream, consumer_group) > 100
```

## 6.3 Consumer Lag

### الاسم

```text
intilaq_redis_stream_consumer_lag
```

### الاستعلام

```promql
sum(intilaq_redis_stream_consumer_lag) by (stream, consumer_group)
```

## 6.4 Consumer Count

### الاسم

```text
intilaq_redis_stream_consumers
```

### الاستعلام

```promql
sum(intilaq_redis_stream_consumers) by (stream, consumer_group)
```

### Consumer Down Candidate

```promql
sum(intilaq_redis_stream_consumers) by (stream, consumer_group) == 0
and
sum(intilaq_redis_stream_pending) by (stream, consumer_group) > 0
```

## 6.5 Dead Letter Stream Length

### الاسم

```text
intilaq_redis_stream_dlq
```

### الاستعلام

```promql
sum(intilaq_redis_stream_dlq) by (stream)
```

### Alert candidate

```promql
sum(intilaq_redis_stream_dlq) by (stream) > 0
```

## 6.6 Collection Errors

### الاسم

```text
intilaq_redis_stream_collection_errors_total
```

### الاستعلام

```promql
sum(rate(intilaq_redis_stream_collection_errors_total[5m])) by (
  stream,
  consumer_group
)
```

---

# 7. Idempotency Metrics

القياس يتم عند `check` و`mark_processed` داخل handlers.

> لا يوجد حاليًا مسار claim مستقل في المشروع، لذلك لا توجد Metrics فعلية لـ claims أو claim duration.

## 7.1 Idempotency Checks

### الاسم

```text
intilaq_idempotency_checks_total
```

### labels

```text
service
operation
result
```

### القيم الحالية لـ result

```text
miss
hit
completed
conflict
```

### كل Checks

```promql
sum(rate(intilaq_idempotency_checks_total[5m])) by (service, result)
```

### Duplicate Checks

```promql
sum(rate(intilaq_idempotency_checks_total{result="hit"}[5m])) by (service)
```

## 7.2 Duplicates

### الاسم

```text
intilaq_idempotency_duplicates_total
```

### الاستعلام

```promql
sum(rate(intilaq_idempotency_duplicates_total[5m])) by (service)
```

### Duplicate Ratio

```promql
100 *
(
  sum(rate(intilaq_idempotency_duplicates_total[5m])) by (service)
  /
  clamp_min(sum(rate(intilaq_idempotency_checks_total[5m])) by (service), 1)
)
```

## 7.3 Conflicts

### الاسم

```text
intilaq_idempotency_conflicts_total
```

### الاستعلام

```promql
sum(rate(intilaq_idempotency_conflicts_total[5m])) by (service)
```

### Conflict Alert Candidate

```promql
sum(rate(intilaq_idempotency_conflicts_total[5m])) by (service) > 0
```

---

# 8. Business Workflow Metrics

الخدمات تستخدم أسماء workflows ثابتة ومحدودة:

```text
document_generation
audio_transcription
email_invitation
password_reset_email
email_verification_code
```

## 8.1 Workflow Started

### الاسم

```text
intilaq_workflow_started_total
```

### الاستعلام

```promql
sum(rate(intilaq_workflow_started_total[5m])) by (workflow)
```

## 8.2 Workflow Completed

### الاسم

```text
intilaq_workflow_completed_total
```

### الاستعلام

```promql
sum(rate(intilaq_workflow_completed_total[5m])) by (workflow)
```

## 8.3 Workflow Failed

### الاسم

```text
intilaq_workflow_failed_total
```

### الاستعلام

```promql
sum(rate(intilaq_workflow_failed_total[5m])) by (workflow)
```

## 8.4 Workflow Failure Ratio

```promql
100 *
(
  sum(rate(intilaq_workflow_failed_total[5m])) by (workflow)
  /
  clamp_min(sum(rate(intilaq_workflow_started_total[5m])) by (workflow), 1)
)
```

## 8.5 Workflow Duration

### الاسم

```text
intilaq_workflow_duration_milliseconds
```

### Average Duration

```promql
sum(rate(intilaq_workflow_duration_milliseconds_sum[5m])) by (workflow)
/
clamp_min(
  sum(rate(intilaq_workflow_duration_milliseconds_count[5m])) by (workflow),
  1
)
```

### p95 Duration

```promql
histogram_quantile(
  0.95,
  sum(rate(intilaq_workflow_duration_milliseconds_bucket[5m])) by (le, workflow)
)
```

---

# 9. Domain Failure Metrics

## 9.1 Domain Failures

### الاسم

```text
intilaq_domain_failures_total
```

### labels

```text
service
operation
failure_type
```

### التصنيفات الحالية

```text
document_processing
email_delivery
transcription
```

### Failure Rate

```promql
sum(rate(intilaq_domain_failures_total[5m])) by (service, operation, failure_type)
```

### Failure Count خلال ساعة

```promql
sum(increase(intilaq_domain_failures_total[1h])) by (
  service,
  operation,
  failure_type
)
```

### Alert candidate

```promql
sum(rate(intilaq_domain_failures_total[5m])) by (failure_type) > 0
```

لا يتم وضع رسالة exception الخام داخل label. التفاصيل الكاملة يجب أن تظهر في Logs وTraces.

---

# 10. Infrastructure Exporter Metrics

هذه Metrics لا ينتجها كود البزنس، بل Exporters منفصلة.

## 10.1 Target Health

### جميع أهداف Prometheus

```promql
up
```

### أهداف Exporters فقط

```promql
up{job=~"redis|postgresql|mongodb"}
```

### عدد أهداف البنية التحتية السليمة

```promql
sum(up{job=~"redis|postgresql|mongodb"})
```

## 10.2 Redis Exporter

### Redis Health

```promql
redis_up
```

### Redis Connected Clients

```promql
redis_connected_clients
```

### Redis Memory Used

```promql
redis_memory_used_bytes
```

### Redis Commands Rate

```promql
rate(redis_commands_processed_total[5m])
```

## 10.3 PostgreSQL Exporter

### PostgreSQL Health

```promql
pg_up
```

### Active Connections

```promql
sum(pg_stat_database_numbackends) by (datname)
```

### Transactions Rate

```promql
sum(rate(pg_stat_database_xact_commit[5m])) by (datname)
```

### Rollback Rate

```promql
sum(rate(pg_stat_database_xact_rollback[5m])) by (datname)
```

## 10.4 MongoDB Exporter

### MongoDB Health

```promql
mongodb_up
```

### Current Connections

```promql
mongodb_connections{state="current"}
```

### Operation Counters Rate

```promql
sum(rate(mongodb_mongod_op_counters_total[5m])) by (type)
```

> إذا كان إصدار exporter المستخدم لا يعرض أحد هذه السلاسل، استخدم Explore في Grafana وابحث عن `redis_`, `pg_` أو `mongodb_` قبل إضافة Panel.

---

# 11. لوحات Grafana المقترحة يدويًا

## Dashboard 1: Service RED

Panels:

1. Request Rate
   ```promql
   sum(rate(intilaq_http_requests_total[5m]))
   ```
2. 5xx Error Rate
   ```promql
   100 * sum(rate(intilaq_http_requests_total{http_response_status_code=~"5.."}[5m])) / clamp_min(sum(rate(intilaq_http_requests_total[5m])), 1)
   ```
3. p50/p95/p99 HTTP Duration.
4. Active Requests.
5. Top Routes by Request Rate.

## Dashboard 2: Workers

Panels:

1. Processed / Failed / Retried / DLQ.
2. Worker Failure Percentage.
3. Worker p95 Processing Duration.
4. Event Rate by Service.
5. Domain Failures.

## Dashboard 3: Outbox

Panels:

1. Pending.
2. Oldest Age.
3. Retrying.
4. Published Rate.
5. Failed Publish Rate.
6. Publish p95.
7. Batch Size.
8. Failed Batches.

## Dashboard 4: Redis Streams

Panels:

1. Stream Length.
2. Pending per Stream and Group.
3. Consumer Lag.
4. Consumer Count.
5. DLQ Length.
6. Collection Errors.

## Dashboard 5: Reliability and Idempotency

Panels:

1. Idempotency Checks by Result.
2. Duplicate Rate.
3. Conflict Rate.
4. Workflow Started vs Completed vs Failed.
5. Workflow Failure Ratio.
6. Workflow p95 Duration.
7. Domain Failure Rate by Type.

## Dashboard 6: Infrastructure

Panels:

1. `redis_up`, `pg_up`, `mongodb_up`.
2. Prometheus Target Health.
3. Redis Memory and Clients.
4. PostgreSQL Connections and Transactions.
5. MongoDB Connections and Operations.

---

# 12. Queries مفيدة للتنبيهات

## Outbox backlog

```promql
sum(intilaq_outbox_pending) > 100
```

## Outbox oldest event

```promql
max(intilaq_outbox_oldest_age) > 300
```

## Worker DLQ

```promql
sum(rate(intilaq_events_total{status="dead_lettered"}[5m])) > 0
```

## Redis lag

```promql
sum(intilaq_redis_stream_consumer_lag) by (stream, consumer_group) > 100
```

## Infrastructure target down

```promql
up{job=~"redis|postgresql|mongodb"} == 0
```

## Workflow failures

```promql
sum(rate(intilaq_workflow_failed_total[5m])) by (workflow) > 0
```

## Domain failures

```promql
sum(rate(intilaq_domain_failures_total[5m])) by (failure_type) > 0
```

## Idempotency conflicts

```promql
sum(rate(intilaq_idempotency_conflicts_total[5m])) by (service) > 0
```

---

# 13. Metrics غير الموجودة حاليًا

لا تبنِ Panels لهذه Metrics قبل إضافة منطقها فعليًا:

```text
intilaq_idempotency_claims_total
intilaq_idempotency_claim_duration_milliseconds
intilaq_workflow_inflight
intilaq_worker_inflight
```

السبب: لا يوجد حاليًا claim helper مستقل أو instrumentation مستقل لهذه المسارات. لا نضيف Metrics وهمية فقط لإكمال شكل الـ Dashboard.

## 14. Verification Checklist قبل اعتماد أي Panel

- تأكد من أن الاستعلام يعيد Series في Prometheus قبل حفظ Panel.
- استخدم الاسم normalized الموجود في `/api/v1/label/__name__/values`.
- تحقق من labels الفعلية عبر Grafana Explore.
- لا تستخدم `rate()` مع snapshot metrics مثل pending وlag وDLQ.
- استخدم `rate()` مع Counters التي تنتهي بـ `_total`.
- استخدم `histogram_quantile()` مع `_bucket`.
- استخدم `sum()` أو `max()` فقط بعد فهم هل القيمة موزعة على أكثر من service.
- راجع نافذة الزمن؛ `5m` مناسبة للـ dashboards العامة، وقد تحتاج `15m` للتنبيهات الأقل حساسية.
- لا تعتبر غياب Series دليلًا على أن التطبيق متوقف قبل التحقق من Collector وPrometheus target.
