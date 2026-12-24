# AsynSMS — 一括SMS配信スケジューリングシステム

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md)

[![Spring Boot](https://img.shields.io/badge/Spring%20Boot-3.5.14-brightgreen)](https://spring.io/projects/spring-boot)
[![Java](https://img.shields.io/badge/Java-21-orange)](https://openjdk.org/projects/jdk/21/)
[![RabbitMQ](https://img.shields.io/badge/RabbitMQ-4.0-ff69b4)](https://www.rabbitmq.com/)
[![Redis](https://img.shields.io/badge/Redis-7-red)](https://redis.io/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0-blue)](https://www.mysql.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**メッセージの信頼性ある配信、分散レート制限、デッドレターキュー、リアルタイム進捗表示を備えたエンタープライズ向け一括SMS配信スケジューリングシステム。**

---

## 目次

- [プロジェクトの特長](#プロジェクトの特長)
- [システム構成](#システム構成)
- [技術スタック](#技術スタック)
- [機能一覧](#機能一覧)
- [クイックスタート](#クイックスタート)
- [使い方](#使い方)
- [API ドキュメント](#api-ドキュメント)
- [データベース設計](#データベース設計)
- [コア技術の詳細](#コア技術の詳細)
- [プロジェクト構成](#プロジェクト構成)
- [運用とトラブルシューティング](#運用とトラブルシューティング)

---

## プロジェクトの特長

| 技術的な課題 | 実装方式 |
|--------------|----------|
| **メッセージの信頼性** | Publisher Confirm + Manual ACK + Dead Letter Queue の三重保護でメッセージの損失ゼロを実現 |
| **分散レート制限** | Redis + Lua スクリプトによるトークンバケット方式。アトミック操作で複数インスタンス間のグローバルな一貫性を保証 |
| **スマートなリトライ** | Spring のデフォルトではなく独自のリトライ処理を実装。失敗後は再パブリッシュしてキュー詰まりを回避（最大3回リトライ） |
| **データの一貫性** | プロデューサーのトランザクションが未コミットのためコンシューマーがデータを読み取れない典型的な二重書き込み問題を解決（requeue で待機・再試行） |
| **リアルタイム進捗** | フロントエンドが SENDING タスクを3秒ごとに自動ポーリングし、プログレスバーを滑らかに更新 |
| **送信の抽象化** | `SmsSender` インターフェースで Mock と実ゲートウェイを分離。Bean を1つ差し替えるだけで Alibaba Cloud / Tencent Cloud / Twilio に対応 |

---

## システム構成

```
                          ┌──────────────────────────────────────────┐
                          │            Docker Compose                │
                          │                                          │
 Browser                  │  ┌─────────┐  ┌────────┐  ┌─────────┐  │
 :8080 ──────────────────┼─→│  App    │  │ Redis  │  │ RabbitMQ│  │
                          │  │ :8080   │  │ :6379  │  │ :5672   │  │
                          │  │ Spring  │  │        │  │ :15672  │  │
                          │  │ Boot    │  │ Token  │  │  Mgmt   │  │
                          │  └───┬─────┘  │ Bucket │  │   UI    │  │
                          │      │        └────────┘  └───┬─────┘  │
                          │      │                         │        │
                          │  ┌───┴───┐               ┌─────┴─────┐ │
                          │  │ MySQL │               │ sms.queue │ │
                          │  │ :3306 │               │  (DLX)→   │ │
                          │  │ 6 tbls │               │ sms.dlq   │ │
                          │  └───────┘               └───────────┘ │
                          └──────────────────────────────────────────┘
```

**メッセージの流れ：**

```
POST /api/tasks
      │
      ▼
TaskService（電話番号を明細に分割、ブラックリスト/配信停止をフィルタリング）
      │
      ▼
MessageProducer（1件ずつ sms.exchange → sms.queue にパブリッシュ）
      │
      ▼
SmsConsumer（トークンバケットレート制限 → MockSmsSender）
      │
      ├─ 成功 ──→ markDetailSuccess + basicAck
      │
      ├─ 失敗 (retryCount<3) ──→ markDetailRetry + retrySend + basicAck
      │
      └─ 失敗 (retryCount≥3) ──→ markDetailFail + basicNack → sms.dlq
```

---

## 技術スタック

| レイヤー | 技術 | 説明 |
|----------|------|------|
| **フレームワーク** | Spring Boot 3.5.14 | 最新の安定版、Java 21 |
| **データベース** | MySQL 8.0 | JPA + Hibernate による自動テーブル生成 |
| **メッセージキュー** | RabbitMQ 4.0 | デッドレターエクスチェンジ + 手動 ACK |
| **キャッシュ** | Redis 7 | Lua スクリプトによるトークンバケットレート制限 |
| **フロントエンド** | Thymeleaf + Bootstrap 5 | タブ型レイアウトのシングルページアプリ |
| **ビルド** | Maven + Docker マルチステージ | ローカルに Maven のインストール不要 |
| **暗号化** | AES-256 (JCA) | API キーの暗号化保存 |
| **CSV** | Jackson CSV | 失敗明細のエクスポート（UTF-8 BOM） |

---

## 機能一覧

- [x] 運用担当者による配信タスクの作成（電話番号アップロード / 仮想ユーザーテーブルからの選択 / テンプレート変数 / 予約配信）
- [x] タスクを明細レコードに分割し、非同期でキューに投入
- [x] 手動 ACK + リトライ（最大3回）+ デッドレターキュー
- [x] グローバルレート制限（Redis Lua トークンバケット、デフォルト毎秒10件）
- [x] ブラックリスト管理（追加 / 削除 / 一覧）
- [x] 配信停止管理（追加 / 削除 / 一覧）
- [x] リアルタイム進捗表示（プログレスバー + 3秒ごとの自動ポーリング）
- [x] 送信明細の確認（ステータス / リトライ回数 / 失敗理由）
- [x] 失敗明細のエクスポート（CSV、UTF-8 BOM で Excel 互換）
- [x] API キーの暗号化保存（AES-256）
- [x] 送信ログの完全な追跡
- [x] Docker Compose によるワンコマンド起動

---

## クイックスタート

### 前提条件

- Docker Desktop（Docker Compose v2 含む）
- 8GB 以上の空きメモリ
- ポート 8080, 3306, 6379, 5672, 15672 が未使用であること

### 起動

```bash
# 1. クローン
git clone <your-repo-url>
cd AsynSMS

# 2. ワンコマンド起動（初回はイメージのダウンロードとビルドで約2〜3分）
docker compose up -d

# 3. 確認
curl http://localhost:8080/actuator/health
# {"status":"UP"} が返る

# 4. ブラウザでアクセス
# メイン画面:  http://localhost:8080
# RabbitMQ:   http://localhost:15672  (asynsms / asynsms123)
# MySQL:      localhost:3306          (asynsms / asynsms123)
```

### 停止

```bash
docker compose down        # データを保持
docker compose down -v     # データを削除
```

---

## API ドキュメント

### タスク管理

| メソッド | パス | 説明 |
|----------|------|------|
| `POST` | `/api/tasks` | タスク作成（自動分割 + キュー投入） |
| `GET` | `/api/tasks` | タスク一覧（進捗率を含む） |
| `GET` | `/api/tasks/{id}` | タスク詳細 |
| `POST` | `/api/tasks/{id}/cancel` | タスクキャンセル |
| `GET` | `/api/tasks/{id}/details` | 送信明細一覧 |
| `GET` | `/api/tasks/{id}/export-failures` | 失敗明細を CSV でエクスポート |

### ブラックリスト管理

| メソッド | パス | 説明 |
|----------|------|------|
| `GET` | `/api/blacklist` | ブラックリスト一覧 |
| `POST` | `/api/blacklist` | ブラックリスト追加 `{"phone":"...", "reason":"..."}` |
| `DELETE` | `/api/blacklist/{id}` | ブラックリスト削除 |

### 配信停止管理

| メソッド | パス | 説明 |
|----------|------|------|
| `GET` | `/api/unsubscribe` | 配信停止一覧 |
| `POST` | `/api/unsubscribe` | 配信停止を追加 |
| `DELETE` | `/api/unsubscribe/{id}` | 配信停止を削除 |

### その他

| メソッド | パス | 説明 |
|----------|------|------|
| `GET` | `/api/virtual-users` | 仮想ユーザー一覧 |
| `GET` | `/` | フロントエンドのメインページ |
| `GET` | `/actuator/health` | ヘルスチェック |

### タスク作成の例

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "taskName": "ダブルイレブンキャンペーン通知",
    "templateContent": "【AsynSMS】{name}様、全品50%オフ！配信停止はTとご返信ください",
    "phones": ["13800010001", "13800010002", "13800010003"],
    "scheduledAt": null
  }'
```

---

## データベース設計

```
sms_task          SMS タスクマスタテーブル
├── id, task_name, template_content
├── total_count, success_count, fail_count
├── status (PENDING/SENDING/COMPLETED/CANCELLED)
└── scheduled_at, created_at, updated_at

sms_detail        送信明細テーブル
├── id, task_id (FK→sms_task), phone, content
├── status (PENDING/SUCCESS/FAIL/SKIPPED)
├── retry_count, fail_reason, sent_at
└── created_at

virtual_user      仮想ユーザーテーブル（シードデータ10件）
blacklist         ブラックリストテーブル
unsubscribe       配信停止テーブル
api_credential    API 認証情報テーブル（AES-256 暗号化保存）
```

---

## コア技術の詳細

### 1. メッセージの信頼性

```java
// RabbitMQConfig.java — パブリッシュ確認 + リターン処理
template.setConfirmCallback((correlationData, ack, cause) -> { ... });
template.setReturnsCallback(returned -> { ... });

// application.yml
spring.rabbitmq.publisher-confirm-type: correlated   // パブリッシュ確認
spring.rabbitmq.publisher-returns: true              // ルーティング不可時のリターン
spring.rabbitmq.listener.simple.acknowledge-mode: manual  // 手動 ACK
```

**フロー図：**
```
Publisher ──→ Exchange ──→ Queue ──→ Consumer
   │              │          │           │
   └─ Confirm ────┘          │           │
                              │           ├─ basicAck (成功)
                              │           └─ basicNack (失敗 → DLQ)
                              │
               ルーティング不可 → Return Callback
```

### 2. トークンバケットレート制限（Redis Lua）

```lua
-- アトミックにトークンを取得
local tokens = redis.call('HMGET', key, 'tokens', 'last_refill')
-- 経過時間に応じてトークンを補充
tokens = math.min(capacity, tokens + (elapsed * rate / 1000))
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
end
redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
```

### 3. デッドレターキューの設計

```
sms.queue 引数:
  x-dead-letter-exchange: sms.dlx.exchange
  x-dead-letter-routing-key: sms.dlq

消費失敗 → basicNack(requeue=false) → sms.dlq へ自動ルーティング
```

### 4. データ一貫性の保証

プロデューサーのトランザクション未コミットによりコンシューマーがデータを読み取れない問題への対策：
```java
// SmsConsumer.java — コンシューマー側の保護
if (detailOpt.isEmpty()) {
    Thread.sleep(200);          // プロデューサーのトランザクションコミットを待機
    channel.basicNack(..., true); // requeue で再試行
    return;
}
```

---

## プロジェクト構成

```
AsynSMS/
├── docker-compose.yml           # MySQL + Redis + RabbitMQ + App
├── Dockerfile                   # Maven マルチステージビルド
├── pom.xml                      # Spring Boot 3.5.14
├── settings.xml                 # Maven Alibaba Cloud ミラー
├── sql/init.sql                 # 6 テーブル + シードデータ
├── src/main/java/com/asynsms/
│   ├── AsynSmsApplication.java  # 起動エントリーポイント
│   ├── config/                  # RabbitMQ / Redis 設定
│   ├── entity/                  # 6 エンティティ + 2 列挙型
│   ├── repository/              # 6 JPA リポジトリ
│   ├── dto/                     # 5 データ転送オブジェクト
│   ├── controller/              # 6 コントローラー
│   ├── service/                 # 4 コアサービス
│   ├── component/               # RateLimiter (Redis Lua)
│   └── sms/                     # SmsSender インターフェース + Mock 実装
├── src/main/resources/
│   ├── application.yml          # 全体設定
│   ├── application-docker.yml   # Docker 上書き設定
│   └── templates/index.html     # フロントエンド SPA
└── src/test/
```

**コード規模：44 ファイル、約 3000 行**

---

## 使い方

### 1. デプロイ

```bash
# クローンして起動
git clone <your-repo-url>
cd AsynSMS
docker compose up -d

# 確認
curl http://localhost:8080/actuator/health
# {"status":"UP"} が返れば起動成功
```

ブラウザで `http://localhost:8080` にアクセスするとメイン画面が表示されます。

### 2. 配信タスクの作成

**Web UI から：**
1. メイン画面を開き、「タスク管理」タブでタスク名と SMS 内容を入力
2. 電話番号を手動入力（1行に1件）、または「仮想ユーザーから選択」をクリックして組み込みのテストユーザー10名から選択
3. SMS 内容は `{name}` テンプレート変数に対応し、送信時にユーザー名へ自動置換
4. 必要に応じて予約送信日時を設定。空欄なら即時送信
5. 「タスク作成」をクリック

**API から：**
```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "taskName": "キャンペーン通知",
    "templateContent": "【AsynSMS】{name}様、全品50%オフ！配信停止はTとご返信ください",
    "phones": ["13800010001", "13800010002", "13800010003"],
    "scheduledAt": null
  }'
```

### 3. 送信進捗の確認

- タスク一覧は3秒ごとに自動更新され、プログレスバーがリアルタイムに進みます
- タスク行の目アイコンをクリックすると、各明細の送信ステータス（SUCCESS / FAIL / SKIPPED）を確認できます
- ステータスの説明：
  - **SUCCESS** — 送信成功
  - **FAIL** — 最大リトライ回数（3回）を超過し、デッドレターキューへ移動
  - **SKIPPED** — ブラックリストまたは配信停止リストに登録されているため送信をスキップ
  - **PENDING** — 送信待ち

### 4. ブラックリストの管理

「ブラックリスト」タブに切り替えます：
- **追加**：電話番号と理由を入力すると、以降のすべてのタスクで自動的にスキップされます
- **削除**：ブラックリストから外すと、以降のタスクでは通常どおり送信されます

```bash
# API から
curl -X POST http://localhost:8080/api/blacklist \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800010099","reason":"ユーザーからスパム苦情"}'

curl -X DELETE http://localhost:8080/api/blacklist/1
```

### 5. 配信停止の管理

「配信停止」タブに切り替えます：
- 機能はブラックリストと同様で、ユーザーが自ら配信停止を返信したケースに適しています
- 配信停止済みの番号もタスク作成時に自動的にフィルタリングされます

### 6. 失敗明細のエクスポート

- タスク一覧で失敗数が 0 より大きい場合、ダウンロードボタンが表示されます
- クリックすると CSV ファイルをエクスポートできます。電話番号、ステータス、リトライ回数、失敗理由、送信日時が含まれます
- CSV は UTF-8 BOM を使用しており、Excel で直接開いても文字化けしません

```bash
# API から
curl -O http://localhost:8080/api/tasks/1/export-failures
```

### 7. 監視とデバッグ

| アドレス | 説明 | アカウント / パスワード |
|----------|------|--------------------------|
| `http://localhost:8080` | メイン画面 | — |
| `http://localhost:15672` | RabbitMQ 管理画面 | `asynsms` / `asynsms123` |
| `http://localhost:8080/actuator/health` | ヘルスチェック | — |

RabbitMQ 管理画面では、`sms.queue` のスループットと `sms.dlq` デッドレターキューの滞留状況を確認できます。

### 8. 設定の調整

`src/main/resources/application-docker.yml` を編集してから App コンテナを再ビルドします：

```yaml
sms:
  mock:
    success-rate: 0.85     # 擬似成功率：0.3（失敗多め）〜 1.0（すべて成功）
    delay-ms: 10           # 擬似送信遅延（ミリ秒）
  rate-limit:
    permits-per-second: 10 # グローバルレート制限（件/秒）
  max-retry: 3             # 最大リトライ回数
```

```bash
docker compose up -d --build app
```

### 9. 停止とクリーンアップ

```bash
docker compose down        # サービスを停止しデータを保持
docker compose down -v     # サービスを停止しすべてのデータを削除
```

---

## 運用とトラブルシューティング

3言語のバックエンド運用・トラブルシューティング手順書（RabbitMQ DLX/DLQ、Redis Lua レート制限、MySQL 診断、Docker Compose ヘルスチェック）：

- 中文: [docs/troubleshooting.md](docs/troubleshooting.md)
- English: [docs/troubleshooting.en.md](docs/troubleshooting.en.md)
- 日本語: [docs/troubleshooting.ja.md](docs/troubleshooting.ja.md)

---

## License

MIT — 自由に使用、変更、配布できます。

---

**Spring Boot + RabbitMQ + Redis + Docker**
