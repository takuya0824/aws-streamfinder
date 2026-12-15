# aws-streamfinder

映画・ドラマのタイトルを検索すると、どのサブスク（Netflix / Amazon Prime Video / Disney+ / Hulu など）で観られるかが分かるアプリ。

![スクリーンショット](./docs/images/screenshot.png)

## 主な機能

- 映画・ドラマをタイトルで検索（上位 8 件をポスター・公開年つきで表示）
- 各作品を見放題で配信しているサービスを、ロゴつきで表示（日本の配信状況）
- TMDb のレスポンスを DynamoDB に 24 時間キャッシュし、同じ検索では TMDb を呼ばない

## 技術スタック

| レイヤー | 技術 | バージョン |
|---|---|---|
| フロントエンド | React + TypeScript + Vite | React 18 / TypeScript 5 / Vite 8 |
| バックエンド | Python / FastAPI | Python 3.12 / FastAPI 0.115 |
| キャッシュ | DynamoDB（ローカルは DynamoDB Local） | - |
| シークレット管理 | Secrets Manager | - |
| ホスティング | S3 + CloudFront | - |
| コンテナ | ECS Fargate + ECR（ALB 経由） | - |
| IaC | CloudFormation | - |
| CI/CD | GitHub Actions | - |
| 外部 API | TMDb API | v3 |

## アーキテクチャ構成図

![アーキテクチャ構成図](./docs/images/architecture.png)

## ディレクトリ構成

```
aws-streamfinder/
├── frontend/              # React + TypeScript
├── backend/               # FastAPI
│   └── tests/             # pytest テスト
├── infra/                 # CloudFormation テンプレート
│   ├── vpc.yml            # VPC・サブネット・IGW
│   ├── dynamodb.yml       # DynamoDB キャッシュテーブル
│   ├── secrets.yml        # Secrets Manager（TMDb アクセストークン）
│   ├── ecr.yml            # ECR リポジトリ
│   ├── ecs.yml            # ECS Fargate・ALB
│   ├── s3.yml             # S3・CloudFront（/api/* を ALB へ転送）
│   └── github-oidc.yml    # GitHub Actions 用の OIDC プロバイダー・デプロイ用 IAM ロール
├── .github/workflows/
│   ├── deploy-backend.yml # テスト → ECR へ push → ECS へデプロイ
│   ├── deploy-frontend.yml # ビルド → S3 へ sync → CloudFront のキャッシュ削除
│   └── branch-policy.yml  # PR の向きとブランチ名の検査
├── docker-compose.yml     # ローカル開発環境
├── .env.example           # 環境変数サンプル
└── docs/images/           # README の画像（スクリーンショット・アーキテクチャ構成図）
```

## 必要な環境

| ツール | バージョン |
|---|---|
| Docker / Docker Compose | Compose v2（`docker compose` コマンド） |
| Node.js | 20.19 以上（フロントエンドを Docker 外でビルドする場合） |
| Python | 3.12（テストを Docker 外で実行する場合） |
| AWS CLI | v2（AWS へデプロイする場合） |
| TMDb の API リードアクセストークン | v4 auth（無料） |

TMDb のトークンは、[TMDb](https://www.themoviedb.org/signup) でアカウントを作成し、設定 → API の「API リードアクセストークン」から発行する。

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

キャッシュテーブルは、バックエンドの起動時に DynamoDB Local へ自動で作られる。

#### 環境変数

`.env` に設定する。AWS では ECS タスク定義（`infra/ecs.yml`）で設定する。

| 変数名 | 説明 | 例 |
|---|---|---|
| `TMDB_ACCESS_TOKEN` | TMDb の API リードアクセストークン（必須。未設定だとバックエンドが起動しない）。AWS では Secrets Manager から注入する | `eyJhbGciOi...` |
| `TMDB_REGION` | 配信サービスを調べる国（ISO 3166-1 の 2 文字）。API はリクエストで国を受け取らず、この値だけで決まる | `JP`（既定） |
| `TMDB_LANGUAGE` | TMDb の検索結果の言語 | `ja-JP`（既定） |
| `AWS_REGION` | DynamoDB のリージョン | `ap-northeast-1`（既定） |
| `DYNAMODB_TABLE_NAME` | キャッシュに使う DynamoDB テーブル名 | `aws-streamfinder-cache`（既定） |
| `DYNAMODB_ENDPOINT_URL` | DynamoDB Local の URL。`docker compose` では自動で設定する。AWS では設定しない | `http://dynamodb-local:8000` |
| `CORS_ALLOW_ORIGINS` | 別オリジンから API を呼ぶことを許可するオリジン（JSON の配列）。`docker compose` ではフロントエンドの `http://localhost:5173` を自動で設定する。本番は画面と API が同じ CloudFront のドメインなので設定しない（どのオリジンも許可しない） | `["http://localhost:5173"]` |
| `CACHE_TTL_SECONDS` | TMDb のレスポンスをキャッシュする秒数 | `86400`（既定。24 時間） |
| `VITE_API_BASE_URL` | フロントエンドが呼ぶバックエンドの URL。ビルド時に埋め込まれる。本番は空にしてビルドし、相対パス（`/api/...`）で呼ぶ | `http://localhost:8000`（既定） |

#### テスト

```bash
# Docker で実行する場合
docker compose run --rm --no-deps backend pytest tests/ -v

# 手元の Python で実行する場合
cd backend
pip install -r requirements.txt
pytest tests/ -v
```

TMDb と DynamoDB をモックしているため、トークンや DynamoDB の準備は不要。

### 2. AWSインフラのデプロイ（CloudFormation）

依存関係の順にデプロイする。実リソースが作成され課金が発生する。

```bash
# 1. VPC
aws cloudformation deploy --template-file infra/vpc.yml --stack-name aws-streamfinder-vpc --region ap-northeast-1

# 2. DynamoDB
aws cloudformation deploy --template-file infra/dynamodb.yml --stack-name aws-streamfinder-dynamodb --region ap-northeast-1

# 3. Secrets Manager（TMDb アクセストークン）
aws cloudformation deploy --template-file infra/secrets.yml --stack-name aws-streamfinder-secrets --region ap-northeast-1 \
  --parameter-overrides TMDbAccessToken=<your-tmdb-access-token>

# 4. ECR
aws cloudformation deploy --template-file infra/ecr.yml --stack-name aws-streamfinder-ecr --region ap-northeast-1

# ※ ECS デプロイ前にバックエンドイメージを ECR へプッシュする（手順 3 参照）

# 5. ECS（ALB含む）
# ECRImageUri は必ず :latest タグを指定する。CI（GitHub Actions）は :latest を push して
# 同じタスク定義のまま再起動するだけなので、別のタグを指定すると新しいイメージが反映されない。
aws cloudformation deploy --template-file infra/ecs.yml --stack-name aws-streamfinder-ecs --region ap-northeast-1 \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides ECRImageUri=<account-id>.dkr.ecr.ap-northeast-1.amazonaws.com/aws-streamfinder-backend:latest

# 6. S3 + CloudFront（ecs スタックの ALB の出力を参照するため、ecs より後に実行する）
aws cloudformation deploy --template-file infra/s3.yml --stack-name aws-streamfinder-s3 --region ap-northeast-1

# 7. GitHub Actions 用の OIDC ロール（ほかのスタックに依存しないので、いつ作ってもよい）
aws cloudformation deploy --template-file infra/github-oidc.yml --stack-name aws-streamfinder-github-oidc --region ap-northeast-1 \
  --capabilities CAPABILITY_NAMED_IAM
```

`<account-id>` は `aws sts get-caller-identity --query Account --output text` で確認できる。

### 3. バックエンドのビルド & デプロイ

通常は GitHub Actions が自動でデプロイする（[CI/CD フロー](#cicd-フロー)）。初回のインフラ構築時や緊急時は手動で行う。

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

通常は GitHub Actions が自動でデプロイする（[CI/CD フロー](#cicd-フロー)）。初回のインフラ構築時や緊急時は手動で行う。

`VITE_API_BASE_URL` を空にしてビルドし、API を相対パス（`/api/...`）で呼ぶようにする。CloudFront が `/api/*` を ALB へ転送する。

```bash
# ビルド
VITE_API_BASE_URL="" npm run build --prefix frontend

# S3 へアップロード
aws s3 sync frontend/dist s3://<s3-bucket> --delete --region ap-northeast-1

# CloudFront キャッシュ削除
aws cloudfront create-invalidation --distribution-id <distribution-id> --paths "/*"
```

`<s3-bucket>` / `<distribution-id>` は `infra/s3.yml` のスタックの出力（`BucketName` / `DistributionId`）から取得できる。

### 5. GitHub Actions の変数と Secret の設定

GitHub Actions は OIDC で IAM ロールを引き受けて AWS にデプロイするので、アクセスキーは使わない。リポジトリの **Settings → Secrets and variables → Actions** に、ロールの ARN（Variables）とアカウント ID（Secrets）を登録する。

| 名前 | 種類 | 説明 |
|---|---|---|
| `AWS_DEPLOY_ROLE_ARN` | Variable | `infra/github-oidc.yml` のスタックの出力 `DeployRoleArn`（`arn:aws:iam::<account-id>:role/aws-streamfinder-github-actions`）。未登録だとデプロイはスキップされる |
| `AWS_ACCOUNT_ID` | Secret | AWS のアカウント ID。ワークフローでは値を使わず、ログで伏せるためだけに参照する |

リポジトリは公開していて、Actions のログは誰でも読める。アカウント ID はロールの ARN・ECR の URL・S3 のバケット名に含まれ、変数の値はログで伏せられない。Secret に登録した値は、ログのどこに出ても（文字列の一部でも）`***` に置き換わる。`AWS_DEPLOY_ROLE_ARN` だけを登録して `AWS_ACCOUNT_ID` を登録しないと、デプロイは最初に止まる。

```bash
gh variable set AWS_DEPLOY_ROLE_ARN --body "$(aws cloudformation describe-stacks --stack-name aws-streamfinder-github-oidc \
  --region ap-northeast-1 --query "Stacks[0].Outputs[?OutputKey=='DeployRoleArn'].OutputValue" --output text)"
aws sts get-caller-identity --query Account --output text | gh secret set AWS_ACCOUNT_ID
```

ロールを引き受けられるのは、このリポジトリの `main` ブランチで動くワークフローだけ。

### 動作確認

```bash
curl "https://<cloudfront-domain>/api/search?query=Inception"
# → 検索結果の JSON
```

ALB は CloudFront からの接続だけを受け付ける（セキュリティグループの接続元を CloudFront の managed prefix list に限定）ので、ALB の DNS 名に直接アクセスしても応答しない。バックエンドのヘルスチェックの状態は、ターゲットグループで確認する。

```bash
aws elbv2 describe-target-health --region ap-northeast-1 \
  --target-group-arn "$(aws elbv2 describe-target-groups --names aws-streamfinder-tg --region ap-northeast-1 --query 'TargetGroups[0].TargetGroupArn' --output text)" \
  --query 'TargetHealthDescriptions[].TargetHealth.State' --output text
# → healthy
```

ブラウザで `https://<cloudfront-domain>` を開くと、AWS 上のフロントエンドとバックエンドで動作を確認できる。

## CI/CD フロー

- `main` ブランチへの push で自動デプロイ（手動実行も可。`main` 以外で手動実行したときはテスト・ビルドだけ）
- `backend/` 配下の変更 → `pytest` を実行し、通過したときだけイメージをビルドして ECR へ push → ECS をローリングアップデート（新しいタスクがヘルスチェックを通ってから古いタスクを止めるので無停止）
- `frontend/` 配下の変更 → ビルドし、S3 へ sync → CloudFront のキャッシュ削除
- `develop` 向けの PR と `hotfix/*` → `main` の PR では、変更した側のテスト（`backend/`）とビルド（`frontend/`）だけを実行する（デプロイしない）。リリース PR（`develop` → `main`）では実行しない（`develop` への PR で確認済み）
- テストとビルドは必須チェックにしておらず、成功を確かめてからマージする
- 変数 `AWS_DEPLOY_ROLE_ARN` がないときは、デプロイをスキップする。AWS のスタックを削除するときは、この変数も削除する（変数を残したままだと、デプロイ先がなくて失敗する）

## データの出典

作品の情報は [TMDB](https://www.themoviedb.org/) の API から、配信サービスの情報は TMDB を通じて [JustWatch](https://www.justwatch.com/) から取得している。

This product uses the TMDB API but is not endorsed or certified by TMDB.

## ライセンス

MIT License。詳細は [LICENSE](./LICENSE) を参照。
