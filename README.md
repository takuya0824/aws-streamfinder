# aws-streamfinder

映画・ドラマのタイトルを検索すると、Netflix / Amazon Prime Video / Disney+ / Huluなど、どのサブスクで観られるかが分かるアプリ。AWS上でのコンテナ本番運用の練習台として作成。

各AWSサービスをなぜ選んだかは [ARCHITECTURE.md](./ARCHITECTURE.md) を参照。

## デモ

https://d2rizx2icu42iu.cloudfront.net

## 前提条件

[TMDb](https://www.themoviedb.org/) のアカウントを作成し、APIリードアクセストークンを取得する（無料）。

1. https://www.themoviedb.org/signup でアカウント作成
2. 設定 → API から「APIリードアクセストークン (v4 auth)」を発行
3. 発行したトークンを `.env` の `TMDB_ACCESS_TOKEN` に設定する（ローカル用）。AWS環境では Secrets Manager に格納する（後述）

## 技術スタック

| レイヤー | 技術 |
|---|---|
| フロントエンド | React + TypeScript + Vite |
| バックエンド | Python / FastAPI |
| キャッシュ/DB | DynamoDB |
| コンテナ | ECS Fargate + ECR |
| ロードバランサ | ALB |
| シークレット管理 | Secrets Manager |
| IaC | CloudFormation |
| 外部API | TMDb API |

## ディレクトリ構成

```
aws-streamfinder/
├── ARCHITECTURE.md        # AWSサービス選定理由
├── frontend/               # React + TypeScript
├── backend/                # FastAPI
├── infra/                  # CloudFormation テンプレート
│   ├── vpc.yml             # VPC・サブネット・IGW
│   ├── ecr.yml              # ECR リポジトリ
│   ├── dynamodb.yml         # DynamoDB キャッシュテーブル
│   ├── secrets.yml          # Secrets Manager (TMDbアクセストークン)
│   ├── ecs.yml              # ECS Fargate・ALB
│   └── s3.yml                # S3 + CloudFront (フロントエンドホスティング、/api/*をALBへプロキシ)
├── docker-compose.yml       # ローカル開発環境
└── .env.example
```

## セットアップ手順

### 1. ローカル開発

```bash
cp .env.example .env  # TMDB_ACCESS_TOKEN を設定
docker compose up --build
```

| サービス | URL |
|---|---|
| フロントエンド | http://localhost:5173 |
| バックエンド API | http://localhost:8000 |
| DynamoDB Local | http://localhost:8001 |

動作確認:

```bash
curl http://localhost:8000/health
curl "http://localhost:8000/api/search?query=Inception"
```

### 2. AWSインフラのデプロイ（CloudFormation）

依存関係の順にデプロイする。実リソースが作成され課金が発生するので、内容を理解した上で実行すること。

```bash
# 1. VPC
aws cloudformation deploy --template-file infra/vpc.yml --stack-name aws-streamfinder-vpc --region ap-northeast-1

# 2. DynamoDB
aws cloudformation deploy --template-file infra/dynamodb.yml --stack-name aws-streamfinder-dynamodb --region ap-northeast-1

# 3. Secrets Manager（TMDbアクセストークン）
aws cloudformation deploy --template-file infra/secrets.yml --stack-name aws-streamfinder-secrets --region ap-northeast-1 \
  --parameter-overrides TMDbAccessToken=<your-tmdb-access-token>

# 4. ECR
aws cloudformation deploy --template-file infra/ecr.yml --stack-name aws-streamfinder-ecr --region ap-northeast-1

# ※ ECS デプロイ前にバックエンドイメージを ECR へプッシュする（手順3参照）

# 5. ECS（ALB含む）
aws cloudformation deploy --template-file infra/ecs.yml --stack-name aws-streamfinder-ecs --region ap-northeast-1 \
  --capabilities CAPABILITY_IAM

# 6. S3 + CloudFront（ecsスタックのALB出力を参照するため、ecsより後に実行する）
aws cloudformation deploy --template-file infra/s3.yml --stack-name aws-streamfinder-s3 --region ap-northeast-1
```

### 3. バックエンドのビルド & デプロイ

```bash
# ECR ログイン
aws ecr get-login-password --region ap-northeast-1 \
  | docker login --username AWS --password-stdin <account-id>.dkr.ecr.ap-northeast-1.amazonaws.com

# ビルド & プッシュ（linux/amd64 指定が必要）
docker buildx build --platform linux/amd64 --provenance=false \
  -t <account-id>.dkr.ecr.ap-northeast-1.amazonaws.com/aws-streamfinder-backend:latest --push ./backend

# ECS を最新イメージで再デプロイ
aws ecs update-service --cluster aws-streamfinder-cluster --service aws-streamfinder-service \
  --force-new-deployment --region ap-northeast-1
```

### 4. フロントエンドのビルド & デプロイ

`VITE_API_BASE_URL` を空にしてビルドすると、API呼び出しが相対パス（`/api/...`）になり、CloudFront側の `/api/*` プロキシ設定と噛み合う。

```bash
# ビルド（相対パスでAPIを呼ぶようにする）
VITE_API_BASE_URL="" npm run build --prefix frontend

# S3へアップロード
aws s3 sync frontend/dist s3://<s3-bucket> --delete --region ap-northeast-1

# 更新を即時反映したい場合はCloudFrontキャッシュを削除
aws cloudfront create-invalidation --distribution-id <distribution-id> --paths "/*"
```

`<s3-bucket>` / `<distribution-id>` は `infra/s3.yml` のスタック出力（`BucketName` / `DistributionId`）から取得できる。

### 動作確認

```bash
curl http://<ALBのDNS名>/health
# → {"status":"ok"}

curl https://<CloudFrontのドメイン>/api/search?query=Inception
# → 検索結果のJSON
```

ブラウザで `https://<CloudFrontのドメイン>` を開けば、AWS上だけで完結したフロントエンド+バックエンドとして使える（ローカルのフロントエンドを別途起動する必要はない）。

## 今回のスコープ（MVP）

- タイトル検索 → TMDbから配信サービス一覧を取得（日本 = JPリージョン固定）
- DynamoDBによるTMDbレスポンスのキャッシュ（TTL 24時間）
- 認証・お気に入り・通知・非同期ワーカーは未実装（[ARCHITECTURE.md](./ARCHITECTURE.md) のロードマップ参照）

## 改善点

今回の開発で複雑さを避けるために妥協した点。詳細と理由は [ARCHITECTURE.md](./ARCHITECTURE.md) の「今回省略した本番対応」を参照。

- ALB自体はHTTPのみ（CloudFront⇔ALB間は平文。ユーザー向けはCloudFrontがHTTPS終端しているので実害は小さい）
- ECSタスクはパブリックサブネット配置（NAT Gateway未使用）
- ECSのタスク数は1（冗長化なし）
- CI/CD未実装（手動デプロイ）
