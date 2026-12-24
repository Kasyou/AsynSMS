# AsynSMS バックエンド運用・トラブルシューティング手順書

> 対象：本リポジトリの現在のコード（Spring Boot 3.5.14 / Java 21 / MySQL 8.0 / Redis 7 / RabbitMQ 4.0 / Docker Compose）。  
> 基本方針：**まず読み取り専用で観測し、原因を特定してから、最後に変更を検討する**。本書のコマンドはすべて読み取り専用で実行可能です。データ削除・キュー削除・ボリューム消去を伴う操作には警告を明記しています。確認なしで実行しないでください。  
> 言語版：[中文](troubleshooting.md) | [English](troubleshooting.en.md) | [日本語](troubleshooting.ja.md)

## 目次

- [0. 迅速な切り分け手順](#0-迅速な切り分け手順)
- [1. RabbitMQ DLX / DLQ の滞留とデッドレター調査](#1-rabbitmq-dlx--dlq-の滞留とデッドレター調査)
- [2. Redis Lua レート制限と接続障害](#2-redis-lua-レート制限と接続障害)
- [3. MySQL スキーマ・クエリ・診断](#3-mysql-スキーマクエリ診断)
- [4. Docker Compose の起動とヘルスチェックの切り分け](#4-docker-compose-の起動とヘルスチェックの切り分け)
- [5. 読み取り専用診断コマンド早見表](#5-読み取り専用診断コマンド早見表)

---

## 0. 迅速な切り分け手順

1. **コンテナの状態とヘルスを確認**：`docker compose ps` で `asynsms-mysql`、`asynsms-redis`、`asynsms-rabbitmq`、`asynsms-app` の4コンテナがすべて `healthy` / `Up` であることを確認します。
2. **アプリのヘルスエンドポイントを確認**：`curl http://localhost:8080/actuator/health`。正常時は `{"status":"UP"}` を返します（`management.endpoints.web.exposure.include` は `health,info` のみ公開）。
3. **アプリログを確認**：`docker compose logs --tail=200 app` で以下のキーワードを探します：
   - `Rate limit acquire timeout after ...ms` / `Rate limit timeout, requeue detailId=...` → 第2章
   - `Detail not found (tx not committed?), requeue` → 第1章
   - `Max retry reached` / `超过最大重试次数` → 第1章
   - `Task stuck, re-enqueue pending details` / `is not in PENDING status, skip enqueue` → 第1章・第3章
4. **ミドルウェアの滞留を確認**：RabbitMQ 管理画面 `http://localhost:15672`（アカウントは `docker-compose.yml` 参照）で `sms.queue` と `sms.dlq` を、Redis で `sms:rate-limit:bucket` を、MySQL で `sms_task` / `sms_detail` を確認します。

---

## 1. RabbitMQ DLX / DLQ の滞留とデッドレター調査

### 1.1 実際のトポロジー（`RabbitMQConfig.java` より）

| オブジェクト | 名前 | 説明 |
|--------------|------|------|
| メインエクスチェンジ | `sms.exchange` | DirectExchange |
| メインキュー | `sms.queue` | durable；キュー引数 `x-dead-letter-exchange=sms.dlx.exchange`、`x-dead-letter-routing-key=sms.dlq` |
| メインバインディング | `sms.exchange` --(`sms.send`)--> `sms.queue` | プロデューサーが使用する routing key |
| デッドレターエクスチェンジ | `sms.dlx.exchange` | DirectExchange |
| デッドレターキュー | `sms.dlq` | durable；routing key `sms.dlq` でバインド |

関連する Spring AMQP 設定（`application.yml`）：`publisher-confirm-type: correlated`、`publisher-returns: true`、`template.mandatory: true`、`listener.simple.acknowledge-mode: manual`、`prefetch: 1`、`retry.enabled: false`、`default-requeue-rejected: false`。

メッセージ `SmsMessage` のフィールド：`detailId`、`taskId`、`phone`、`content`、`retryCount`。

### 1.2 消費とデッドレターの経路（`SmsConsumer.java`、`MessageProducer.java` より）

| シナリオ | コードの動作 | キューの結果 |
|----------|--------------|--------------|
| `sms_detail` が見つからない（プロデューサーのトランザクションが未コミット） | ログ `Detail not found (tx not committed?), requeue`、`Thread.sleep(200)` 後に `basicNack(requeue=true)` | `sms.queue` に戻り再配信 |
| 明細がすでに `SUCCESS` または `FAIL` | 冪等スキップで `basicAck` | `sms.queue` から削除、再送なし |
| `smsSender.send` が失敗（`success=false`） | `markDetailRetry`（`retry_count+1`、`fail_reason` を記録）→ `retrySend`（`retryCount+1` 後に `sms.exchange` / `sms.send` へ再パブリッシュ）→ 元メッセージを `basicAck` | 新メッセージが `sms.queue` に入る。**DLQ には入らない** |
| 送信中に例外が発生 | `markDetailRetry("发送异常: ...")` → `retrySend` → `basicAck` | 上記と同じく `sms.queue` へ |
| メッセージの `retryCount >= sms.max-retry`（デフォルト 3） | `markDetailFail(..., "超过最大重试次数(3)", retryCount)` → `basicNack(requeue=false)` | `sms.dlx.exchange` 経由で `sms.dlq` へルーティング |
| トークンバケットを5秒以内に取得できない | `log.warn("Rate limit timeout, requeue detailId=...")` → `basicNack(requeue=true)` | `sms.queue` に戻る。**DLQ には入らない**（第2章参照） |

> 重要な事実：**`sms.dlq` に入るのは `retryCount >= max-retry` で `basicNack(requeue=false)` されたメッセージだけ**です。レート制限タイムアウトは `requeue=true` のため、`sms.queue` の再配信が増えるだけで DLQ は増えません。  
> また、コード内に `sms.dlq` のリスナーやデッドレターの自動リプレイ API はありません。DLQ のメッセージは手動対応するまで滞留し続けます。

### 1.3 読み取り専用の確認コマンド

```bash
# キューの滞留・未確認数・コンシューマー数（コンテナ内で rabbitmqctl を実行）
docker compose exec rabbitmq rabbitmqctl list_queues -p / name messages messages_ready messages_unacknowledged consumers

# キュー引数を確認し、DLX 設定が存在することを確認
docker compose exec rabbitmq rabbitmqctl list_queues -p / name arguments

# エクスチェンジとバインディングを確認
docker compose exec rabbitmq rabbitmqctl list_exchanges -p / name type durable
docker compose exec rabbitmq rabbitmqctl list_bindings -p / source_name destination_name routing_key

# 拒否・デッドレター統計を確認（有効な場合）
docker compose exec rabbitmq rabbitmqctl list_queues -p / name message_stats.publish message_stats.deliver_get message_stats.redeliver
```

RabbitMQ 管理 HTTP API（読み取り専用；アカウントは `docker-compose.yml` の RabbitMQ アカウント。`-u` でパスワードを対話入力し、シェル履歴に残さない）：

```bash
# キュー詳細（arguments、messages、messages_unacknowledged を含む）
curl -u asynsms http://localhost:15672/api/queues/%2F/sms.queue
curl -u asynsms http://localhost:15672/api/queues/%2F/sms.dlq

# 非破壊的なメッセージ確認：ackmode=ack_requeue_true はメッセージをキューに戻すため消費されない
curl -u asynsms -X POST http://localhost:15672/api/queues/%2F/sms.dlq/get \
  -H "content-type: application/json" \
  -d '{"count":5,"ackmode":"ack_requeue_true","encoding":"auto"}'
```

管理画面での注意：`sms.dlq` の **Get messages** でプレビューする際は、リキューされるモード（バージョンにより `Nack message requeue true` または `Ack message requeue true` など）を選択してください。`Ack` / `Nack requeue false` を選ぶとメッセージが実際に削除されます。

### 1.4 切り分け判断表

| 現象 | 最初に確認する点 | 推奨対応（非破壊を優先） |
|------|------------------|--------------------------|
| `sms.queue` の ready が増え続け、`consumers` が 0 | アプリが起動し RabbitMQ に接続できているか（`docker compose logs app`） | まずアプリ・ネットワークを復旧。キューを purge しない |
| `sms.queue` の `unacknowledged` が長時間 > 0 | コンシューマーがレート制限・SMS 送信遅延・Redis/DB 障害で詰まっていないか。`prefetch=1` のため各コンシューマーの未確認は最大1件 | 第2章・第3章で下流の詰まりを解消。必要なら app コンテナを再起動し未確認メッセージを再配信させる |
| `sms.queue` で再配信が繰り返され、DLQ は増えない | ログに `Detail not found`（トランザクション順序）や `Rate limit timeout`（レート制限タイムアウト）がないか | 前者は短時間のリトライで自己回復することが多い。継続する場合は DB 接続・トランザクションを確認。後者はレート制限を調整（第2章） |
| `sms.dlq` が増加 | ログ `Max retry reached`、`sms_detail.status='FAIL'` かつ `fail_reason='超过最大重试次数(3)'` | まず MySQL で明細状態を確認し、手動リプレイの要否を判断。**キュー削除や DLQ の purge は行わない** |
| 起動時にキュー宣言で `PRECONDITION_FAILED` | 永続ボリュームに同名キューが異なる引数（例：`x-dead-letter-exchange` 欠落）で既存 | キュー引数を確認し、停止・再構築の影響を評価してから対応。稼働中にキューを削除しない |
| プロデューサー側に `[CONFIRM FAIL]` や `[RETURN]` が出る | `sms.exchange`、`sms.send` → `sms.queue` のバインディングが変更されていないか。mandatory のルーティング失敗は Returns を発生させる | トポロジーを復旧（アプリ起動時に自動宣言される）。キュー名を手動で変更しない |

### 1.5 DLQ の手動リプレイに関する注意

リポジトリには**リプレイ API がありません**。手動でリプレイする場合は冪等保護に注意してください：

1. まず MySQL で `sms_detail.status` を確認します。対象明細が既に `FAIL` の場合、`SmsConsumer` は冪等保護で `basicAck` しスキップします（さらに `retryCount >= max-retry` のメッセージは再び `basicNack` されて DLQ に戻ります）。**DLQ のメッセージを `sms.exchange` / `sms.send` に再パブリッシュするだけでは SMS は再送されません。**
2. 実際に再試行するには、業務判断のうえで対象 `sms_detail` の `status` を `PENDING`、`retry_count` を 0 に戻し（**書き込み操作**。事前にバックアップし影響範囲を確認）、正しい JSON（`detailId`、`taskId`、`phone`、`content`、`retryCount`）で `sms.exchange` / `sms.send` に再パブリッシュするか、RabbitMQ Shovel / 管理画面から手動再送します。
3. 根本原因（ゲートウェイ、テンプレート、電話番号）を修正する前に一括リプレイすると、再び DLQ が溢れます。

---

## 2. Redis Lua レート制限と接続障害

### 2.1 実装の要点（`RateLimiter.java`、`RedisConfig.java`、`application.yml` より）

- Redis キー：`sms:rate-limit:bucket`（Hash、フィールドは `tokens`、`last_refill`。スクリプト実行ごとに `EXPIRE key 60` を設定し、60秒間アクセスがないと自動失効し、次回呼び出し時に満タンで再作成）。
- バケット容量：コード定数 `CAPACITY = 20`（約2秒分のトークン。短時間のバーストを許容）。
- レート：設定 `sms.rate-limit.permits-per-second`。`application.yml` と `application-docker.yml` のデフォルトはいずれも 10（件/秒；`application-docker.yml` で上書きしない限り `application.yml` の値を継承）。
- スクリプト：`HMGET` で読み取り → `elapsed * rate / 1000` で補充（上限 capacity）→ 不足なければ減算して 1 を返す → `HMSET` で書き戻し → `EXPIRE 60`。Redis 上でアトミックに実行。
- コンシューマーからの呼び出し：`SmsConsumer` の `rateLimiter.acquire(5000)`。内部の `tryAcquire()` が失敗すると `Thread.sleep(50)` でタイムアウトまでループし、`Rate limit acquire timeout after 5000ms` をログ出力。続いてコンシューマーが `Rate limit timeout, requeue detailId=...` を出力し `basicNack(requeue=true)` を実行。
- 時刻ソース：スクリプト内の `now` はアプリ側の `System.currentTimeMillis()`（ARGV[3]）で渡され、`elapsed = max(0, now - last_refill)` として計算。
- 接続設定：`spring.data.redis.host`（ローカル既定は `localhost`、docker プロファイルは `redis`）、`port: 6379`、`timeout: 3000ms`、Lettuce プール `max-active: 16`、`max-idle: 8`、`min-idle: 2`。シリアライザーはすべて `StringRedisSerializer`。

### 2.2 読み取り専用の確認コマンド

```bash
# 疎通確認（docker-compose の healthcheck と同じ）
docker compose exec redis redis-cli ping

# トークンバケットの状態確認：キーが存在しないのは正常（未使用、または TTL 60秒で失効）
docker compose exec redis redis-cli TYPE sms:rate-limit:bucket
docker compose exec redis redis-cli HGETALL sms:rate-limit:bucket
docker compose exec redis redis-cli TTL sms:rate-limit:bucket

# Redis の基本状態
docker compose exec redis redis-cli INFO clients
docker compose exec redis redis-cli INFO stats
docker compose exec redis redis-cli SLOWLOG GET 10
```

`HGETALL` の想定フィールド：`tokens`（残トークン数の数値文字列）、`last_refill`（前回補充時刻のミリ秒タイムスタンプ文字列）。

### 2.3 よくある障害と対処

| 現象 / ログ | 原因の見立て | 推奨対応 |
|-------------|--------------|----------|
| `Rate limit acquire timeout after 5000ms` と `Rate limit timeout, requeue detailId=...` が多発。`sms.queue` の ready/再配信が多く、`sms.dlq` は増えない | 投入速度が `permits-per-second`（既定 10/s）を超過、または複数インスタンスでバケットを共有して枯渇 | ピークスループットを確認し、`sms.rate-limit.permits-per-second` を調整（`application.yml` / `application-docker.yml` を編集後、app を再ビルド・再起動：`docker compose up -d --build app`）。`sms.queue` の消費速度と `messages_unacknowledged` を監視。“高速化”のために Redis キーを削除しない |
| 複数 app インスタンスでトークン補充がおかしい、`HGETALL` の `last_refill` がほとんど進まない | スクリプトはアプリ側の `System.currentTimeMillis()` を使用。インスタンス間の時計ずれにより `elapsed` が過小評価（または `math.max(0, ...)` で 0 に丸められる） | 各ホストの時計を NTP 等で同期し、`tokens` / `last_refill` の変化を再確認 |
| ログに `RedisConnectionFailureException` / `Unable to connect to Redis`、起動時に Lettuce 接続失敗 | Redis コンテナが healthy でない、ポート/ネットワーク差異、プロファイル誤り（ホストで docker プロファイルなし実行時は `localhost:6379`、コンテナ内は `SPRING_PROFILES_ACTIVE=docker` で `redis:6379`） | まず `docker compose ps`、`docker compose logs redis` を確認し、`asynsms-redis` が healthy・ポート 6379 が空き・app が docker プロファイルを使用していることを確認。Redis 停止中は `SmsConsumer` が `rateLimiter.acquire` で例外を出しメッセージは ACK されない。復旧後に `sms.queue` の未確認数・再配信を監視し、キューを削除しない |
| `sms:rate-limit:bucket` が存在しない / `TTL` が 60 前後 | 正常：初回リクエスト時に遅延生成され、スクリプト実行ごとに TTL が 60秒にリセットされる | 対応不要。`tokens` を手書きしない |
| Redis のメモリ・接続数異常 | プールは `max-active: 16`、`max-idle: 8`、`min-idle: 2` 固定。`INFO clients` で飽和を確認し、外部ツール等のコネクションリークの疑いを確認 | ログと `INFO` を根拠に判断。プール変更は設定変更と app の再ビルド・再起動が必要 |
| レート制限が「厳しすぎる/緩すぎる」 | バケット容量は `permits-per-second` と無関係に 20 固定。短時間のバーストは最大 20 トークンまで消費可能 | 業務量に対して `permits-per-second` を評価。設計通りの挙動であり障害ではない |

> 注意：レート制限タイムアウトは `basicNack(requeue=true)` のため、長時間続くと `sms.queue` 内でホットな再配信ループが発生し、`prefetch=1` の消費枠を占有します。Redis キー削除ではなく、レート設定または下流問題の解消で対処してください。

---

## 3. MySQL スキーマ・クエリ・診断

### 3.1 実際のテーブル構造とインデックス（`sql/init.sql` と JPA エンティティより）

データベース名：`asynsms`（`docker-compose.yml` の `MYSQL_DATABASE`、`application*.yml` の接続 URL も `asynsms`）。全テーブルは `InnoDB`、`utf8mb4`。Hibernate は `ddl-auto: update` のため起動時にスキーマを調整する場合があります。`application.yml` は `show-sql: false`、`open-in-view: false`、Hikari プールは `minimum-idle: 5`、`maximum-pool-size: 20`。

| テーブル | 正確なカラム名 | 制約 / インデックス |
|----------|----------------|---------------------|
| `sms_task` | `id`, `task_name`, `template_content`, `total_count`, `success_count`, `fail_count`, `status`, `scheduled_at`, `created_at`, `updated_at` | PK `id`；`status` は `PENDING` / `SENDING` / `COMPLETED` / `CANCELLED`；インデックス `idx_status(status)`、`idx_created_at(created_at)` |
| `sms_detail` | `id`, `task_id`, `phone`, `content`, `status`, `retry_count`, `fail_reason`, `sent_at`, `created_at` | PK `id`；`status` は `PENDING` / `SUCCESS` / `FAIL` / `SKIPPED`；インデックス `idx_task_id(task_id)`、`idx_status(status)`、`idx_phone(phone)`；外部キー `fk_detail_task(task_id)` → `sms_task(id)` `ON DELETE CASCADE` |
| `virtual_user` | `id`, `name`, `phone`, `email`, `created_at` | ユニークインデックス `uq_phone(phone)`；シードデータ10件 |
| `blacklist` | `id`, `phone`, `reason`, `created_at` | ユニークインデックス `uq_phone(phone)`；シードデータ1件（`13800010099`） |
| `unsubscribe` | `id`, `phone`, `reason`, `created_at` | ユニークインデックス `uq_phone(phone)` |
| `api_credential` | `id`, `provider_name`, `api_key`, `api_secret`, `endpoint_url`, `is_active`, `created_at`, `updated_at` | `api_key` / `api_secret` は暗号化して保存；**調査時にこの2カラムを SELECT・エクスポートしない** |

補足：
- `sql/init.sql` の先頭に `SET NAMES utf8mb4;` が含まれています（`TEST-REPORT.md` の Bug #1 修正）。MySQL コンテナ初期化時の中国語シードデータ二重エンコードを防ぎます。
- `sql/init.sql` は MySQL コンテナの `/docker-entrypoint-initdb.d/init.sql` にマウントされ、**`mysql-data` ボリュームが空の初回初期化時のみ実行**されます。既存ボリュームに対して後から `init.sql` を変更しても反映されません。
- タスク進捗は `progressPercent = (success_count + fail_count) * 100 / total_count`（`TaskResponse.from`）。`SKIPPED` 明細は分子に含まれないため、スキップされた番号を含むタスクは完了後も 100% 未満になる場合があります（現行実装の挙動）。

### 3.2 接続・状態の読み取り専用チェック

```bash
# コンテナとヘルスの状態（Healthcheck は mysqladmin ping）
docker compose ps mysql
docker inspect --format '{{.State.Health.Status}}' asynsms-mysql

# MySQL クライアントへ接続（-p でパスワードを対話入力し、コマンドラインに平文を残さない）
docker compose exec mysql mysql -u asynsms -p asynsms

# mysql> 内で実行：
SHOW DATABASES;
SHOW TABLES;
SHOW CREATE TABLE sms_detail;
SHOW INDEX FROM sms_detail;
SHOW VARIABLES LIKE 'character_set%';
SHOW PROCESSLIST;
```

### 3.3 よく使う読み取り専用診断 SQL

```sql
-- 1) SENDING のまま滞留しているタスク（30秒周期の TaskScanScheduler の復旧処理と照合）
SELECT id, task_name, total_count, success_count, fail_count, status,
       scheduled_at, created_at, updated_at
FROM sms_task
WHERE status = 'SENDING'
ORDER BY updated_at ASC;

-- 2) 滞留タスク内の未処理明細（updated_at が2分以上前なら要注目）
SELECT task_id, status, COUNT(*) AS cnt
FROM sms_detail
WHERE task_id IN (SELECT id FROM sms_task WHERE status = 'SENDING')
GROUP BY task_id, status;

-- 3) 予定時刻に到達したがまだ投入されていない PENDING タスク（スケジューラーは5秒周期）
SELECT id, task_name, scheduled_at, created_at
FROM sms_task
WHERE status = 'PENDING'
  AND scheduled_at IS NOT NULL
  AND scheduled_at <= NOW()
ORDER BY scheduled_at ASC;

-- 4) 失敗明細とリトライ状況（DLQ との対応確認）
SELECT id, task_id, phone, status, retry_count, fail_reason, sent_at
FROM sms_detail
WHERE status = 'FAIL'
ORDER BY retry_count DESC, id DESC
LIMIT 50;

-- 5) リトライ回数分布と失敗理由の集計
SELECT retry_count, fail_reason, COUNT(*) AS cnt
FROM sms_detail
WHERE status = 'FAIL'
GROUP BY retry_count, fail_reason
ORDER BY cnt DESC;

-- 6) タスク単位の進捗とスキップ件数の照合
SELECT t.id, t.task_name, t.status, t.total_count, t.success_count, t.fail_count,
       SUM(d.status = 'SUCCESS') AS detail_success,
       SUM(d.status = 'FAIL')    AS detail_fail,
       SUM(d.status = 'SKIPPED') AS detail_skipped,
       SUM(d.status = 'PENDING') AS detail_pending
FROM sms_task t
LEFT JOIN sms_detail d ON d.task_id = t.id
GROUP BY t.id, t.task_name, t.status, t.total_count, t.success_count, t.fail_count
ORDER BY t.id DESC
LIMIT 20;

-- 7) ブラックリスト / 配信停止フィルタの確認
SELECT id, phone, reason, created_at FROM blacklist ORDER BY id DESC LIMIT 20;
SELECT id, phone, reason, created_at FROM unsubscribe ORDER BY id DESC LIMIT 20;

-- 8) シードデータと文字コードの抜き取り確認（文字化け時は HEX と接続文字コードを確認）
SELECT id, name, phone, HEX(name) AS name_hex FROM virtual_user ORDER BY id;
```

> `api_credential` を確認する場合は非機密カラムのみ（例：`id, provider_name, endpoint_url, is_active, created_at, updated_at`）。`SELECT api_key, api_secret` は行わないでください。

### 3.4 MySQL に関するよくある問題

| 現象 | 調査内容 | 推奨対応 |
|------|----------|----------|
| タスクが長時間 `SENDING` で、ログに `Task stuck, re-enqueue pending details: id=..., pendingCount=...` | 上記 SQL 1/2 を実行し、`SmsConsumer` と RabbitMQ キューを照合 | 注意：`TaskScanScheduler.recoverStaleSendingTasks()` は `messageProducer.enqueueTask(taskId)` を呼びますが、`enqueueTask` はタスク状態が `PENDING` の場合のみ投入します。`SENDING` のタスクでは `is not in PENDING status, skip enqueue` をログ出力して返ります（現行コードの事実）。そのため復旧スケジューラーだけでは滞留した `SENDING` タスクが再投入されない可能性があります。対象タスクの明細と `sms.queue`/`sms.dlq` を手動確認して対応を判断し、状態を書き換えて問題を隠さない |
| `SENDING` タスクの明細はすべて処理済みなのに状態が `COMPLETED` にならない | `pendingCount == 0` ならスケジューラー（30秒周期）が `COMPLETED` にする。アプリ稼働とログが正常か確認 | 1周期待って再確認。アプリが停止している場合は先に復旧 |
| 予約タスクが発火しない | SQL 3。`scheduled_at` の値・タイムゾーンと `updated_at`、スケジューラーの `@Scheduled(fixedRate = 5000)` を確認 | アプリの時計と `serverTimezone=Asia/Shanghai` を確認し、タスク状態が `PENDING` のままか確認（`CANCELLED` は発火しない） |
| キャンセルで `任务发送中，无法取消` / `任务已完成，无法取消` / `任务已取消` が返る | `TaskService.cancelTask` は `SENDING` / `COMPLETED` / `CANCELLED` を明示的に拒否（`TEST-REPORT.md` Bug #3 修正後の挙動） | 想定どおりのバリデーションであり障害ではない。キャンセル可能なのは `PENDING` のみで、キャンセル時は `PENDING` 明細が一括で `SKIPPED` になる |
| 中国語の文字化け（シードデータ、`blacklist.reason` など） | `SHOW VARIABLES LIKE 'character_set%';` と SQL 8 の `HEX(name)` | `init.sql` に `SET NAMES utf8mb4;` があり、初期化時にボリュームが空だったことを確認。既に誤って書き込まれたデータは再起動では直らず、再初期化の要否を評価（**破壊的、慎重に**。4.4 参照） |
| アプリで DB 接続タイムアウト / コネクションプール枯渇 | `SHOW PROCESSLIST;` で長時間トランザクションやロック待ちを確認。Hikari `maximum-pool-size: 20` | まず遅いクエリや長いトランザクションを特定（大量タスク作成時は `createTask` トランザクション内で明細を1件ずつ保存し投入）。まず読み取り専用で診断し、セッション終了は必要時のみ慎重に実施 |
| `sql/init.sql` を変更しても反映されない | `mysql-data` ボリュームが既に存在し、entrypoint の初期化スクリプトは再実行されない | データ破棄が許容できる場合のみ 4.4 に従ってボリュームを再作成。通常の変更はアプリ/マイグレーション手順で評価 |
| 外部キーカスケードで明細が消える | `fk_detail_task ... ON DELETE CASCADE`：`sms_task` 行を削除すると `sms_detail` も連鎖削除 | `sms_task` 行を安易に削除しない。調査は読み取り専用クエリで十分 |

---

## 4. Docker Compose の起動とヘルスチェックの切り分け

### 4.1 サービストポロジー（`docker-compose.yml` より）

| サービス | コンテナ名 | イメージ | ポート | ヘルスチェック | 備考 |
|----------|------------|----------|--------|----------------|------|
| `mysql` | `asynsms-mysql` | `mysql:8.0` | `3306:3306` | `mysqladmin ping -h localhost -u root ...`、10s 間隔 / 5s タイムアウト / 10 回 | ボリューム `mysql-data:/var/lib/mysql`；`./sql/init.sql:/docker-entrypoint-initdb.d/init.sql` |
| `redis` | `asynsms-redis` | `redis:7-alpine` | `6379:6379` | `redis-cli ping`、10s / 3s / 10 回 | — |
| `rabbitmq` | `asynsms-rabbitmq` | `rabbitmq:4.0-management-alpine` | `5672:5672`（AMQP）、`15672:15672`（管理 UI） | `rabbitmq-diagnostics check_port_connectivity`、15s / 10s / 10 回 | — |
| `app` | `asynsms-app` | ローカルの `Dockerfile` でビルド（マルチステージ：`maven:3.9-eclipse-temurin-21-alpine` → `eclipse-temurin:21-jre-alpine`） | `8080:8080` | コンテナの healthcheck なし。`/actuator/health` で確認 | 環境変数 `SPRING_PROFILES_ACTIVE=docker`；`depends_on` は3依存すべて `condition: service_healthy` |

ネットワーク：`asynsms-net`（bridge）。docker プロファイルの設定は `application-docker.yml`：MySQL ホスト `mysql`、Redis ホスト `redis`、RabbitMQ ホスト `rabbitmq`。

### 4.2 起動とヘルス確認（読み取り専用 / 非破壊）

```bash
# 全サービスの状態とヘルス
docker compose ps

# 依存サービスのヘルス状態
docker inspect --format '{{.Name}} => {{.State.Health.Status}}' asynsms-mysql asynsms-redis asynsms-rabbitmq

# 各サービスのログ（起動失敗の原因調査）
docker compose logs --tail=200 mysql
docker compose logs --tail=200 redis
docker compose logs --tail=200 rabbitmq
docker compose logs --tail=200 app

# アプリのヘルスエンドポイント（正常時は {"status":"UP"}）
curl -s http://localhost:8080/actuator/health

# メインページの到達性
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/

# ポート使用状況の確認（Windows PowerShell の例）
Get-NetTCPConnection -LocalPort 8080,3306,6379,5672,15672 -ErrorAction SilentlyContinue |
  Select-Object LocalPort, State, OwningProcess
```

### 4.3 よくある起動問題

| 現象 | 確認ポイント | 推奨対応 |
|------|--------------|----------|
| `docker compose up -d` 後に `app` が再起動を繰り返す、または起動しない | `depends_on` は mysql/redis/rabbitmq すべてが `service_healthy` を要求。まず `docker compose ps` で3者が healthy か確認 | 依存コンテナが unhealthy の原因（ログ、ポート、ボリューム権限）を解消してから app を確認。`--no-deps` で強制的にヘルス依存を回避しない |
| `app` が `mysql`/`redis`/`rabbitmq` に接続できない | `SPRING_PROFILES_ACTIVE=docker` で `application-docker.yml` が有効か。ホストで `mvn spring-boot:run` すると既定の `application.yml` を使い `localhost` に接続 | コンテナ内は docker プロファイルを維持。ローカル実行時はローカルのミドルウェアとポートマッピングを確認 |
| `application.yml` / `application-docker.yml` の変更が反映されない | 設定はイメージに同梱されるため、`restart` だけでは再ビルドされない | README どおり `docker compose up -d --build app` で再ビルド・起動 |
| `docker compose up -d` でポートバインド失敗（address already in use） | 8080/3306/6379/5672/15672 がホストの他プロセスに占有されていないか | 競合プロセスを停止するかホスト側ポートマッピングを変更。上記のポート確認コマンドで占有元を特定 |
| MySQL のヘルスチェックが `starting` / `unhealthy` のまま | `docker compose logs mysql` で初期化失敗（初回は `init.sql` 実行）、ボリューム破損、ディスク容量を確認 | `mysql-data` ボリュームを安易に削除せず、バックアップと原因確認を先に行う。初回初期化が遅い場合はリトライ回数内で待機 |
| RabbitMQ 管理 UI（15672）に接続できない | コンテナが healthy か、ポートマッピングされているか、`http://localhost:15672` にアクセスしているか | `docker compose logs rabbitmq` と `docker compose ps` を確認。管理アカウントは `docker-compose.yml` 参照 |
| RabbitMQ 起動時にキュー/ユーザー関連の競合 | compose の既定ユーザー/パスワード環境変数を変更したまま旧データ（永続化している場合）を再利用していないか | compose 設定とコンテナログを確認。本リポジトリの compose は RabbitMQ に永続ボリュームを設定していないため、コンテナ再起動でキューメタデータが失われる（本番では永続化を別途検討） |
| `app` 起動後 `/actuator/health` が UP でない、または 404 | 公開は `health,info` のみ。404 はルーティング/アプリ未起動、500/DOWN は app ログで依存ヘルスインジケーターを確認 | ログから該当依存（DB/Redis/RabbitMQ）を特定し先に修復 |
| フロントエンドは 200 だが API が失敗する | `/api/...` の 4xx/5xx は app ログと `GlobalExceptionHandler` の出力を確認 | パラメータ検証エラーは 400 でフィールド情報を返す。想定外例外は 500 `服务器内部错误` のためスタックトレースで特定 |
| `TEST-REPORT.md` の過去問題（SENDING 滞留 / キャンセル無視 / シード文字化け）が再発 | 報告書では Bug #1〜#3 は修正・回帰済み。再発時は本書の第1章・第3章で照合 | 該当章に従い読み取り専用で確認。ロールバックや DB の直接変更をしない |

### 4.4 停止・クリーンアップとデータ消失リスクの警告

```bash
docker compose down        # コンテナとネットワークを停止・削除、mysql-data ボリュームは保持
docker compose down -v     # mysql-data ボリュームも削除：全データと初期化結果が失われる
```

> ⚠️ **破壊的操作の警告**：`docker compose down -v`、ボリューム削除、RabbitMQ キュー削除（`sms.queue` / `sms.dlq`）、キューの purge、`sms_detail` 状態の一括更新、`DELETE FROM sms_task`（`sms_detail` へ連鎖削除）は不可逆または業務影響を伴います。必ずバックアップ・影響範囲の確認・承認を行ってから実行してください。本書は既定で読み取り専用の診断のみを扱います。

---

## 5. 読み取り専用診断コマンド早見表

```bash
# コンテナ状態 + ヘルス
docker compose ps
curl -s http://localhost:8080/actuator/health

# RabbitMQ：滞留とコンシューマー
docker compose exec rabbitmq rabbitmqctl list_queues -p / name messages messages_ready messages_unacknowledged consumers
docker compose exec rabbitmq rabbitmqctl list_bindings -p / source_name destination_name routing_key

# Redis：レート制限バケットの状態
docker compose exec redis redis-cli PING
docker compose exec redis redis-cli HGETALL sms:rate-limit:bucket
docker compose exec redis redis-cli TTL sms:rate-limit:bucket

# MySQL：タスクと明細の概要（mysql クライアント接続後）
# SELECT id, status, total_count, success_count, fail_count FROM sms_task ORDER BY id DESC LIMIT 10;
# SELECT task_id, status, COUNT(*) FROM sms_detail GROUP BY task_id, status ORDER BY task_id DESC LIMIT 30;

# アプリログのキーワード
docker compose logs --tail=500 app | Select-String -Pattern "Rate limit|Max retry|Detail not found|Task stuck|is not in PENDING|ERROR|WARN"
```

> 注：上記のコマンドとフィールドは、本リポジトリのコード、設定、`sql/init.sql`、`docker-compose.yml` から直接取得したものです。ここに記載のないテーブル名・キュー名・Redis キー・エンドポイントは本プロジェクトに存在しません。調査時に推測で作り出さないでください。
