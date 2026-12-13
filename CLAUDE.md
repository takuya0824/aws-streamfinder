# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

aws-streamfinder — 映画/ドラマのタイトルを検索し、どのサブスク配信サービス（Netflix, Amazon Prime Video, Disney+, Huluなど）で観られるかを表示するアプリ。React + TypeScript フロントエンド（S3 + CloudFront）、FastAPI バックエンド（ECS Fargate + ALB）、DynamoDB キャッシュ、CloudFormation で構築。データソースは TMDb API。AWS本番コンテナ運用の練習用プロジェクトなので、各AWSサービスの選定理由は必ず `notes/ARCHITECTURE.md`（git の管理外）に追記・維持すること。

## Common commands

### Local development (Docker)

```bash
cp .env.example .env       # TMDB_ACCESS_TOKEN を設定
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- DynamoDB Local: http://localhost:8001

### Backend (from `backend/`)

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload           # 起動には TMDB_ACCESS_TOKEN, DYNAMODB_* env が必要
pytest tests/ -v                        # 全テスト実行
pytest tests/test_search.py -v          # 単一ファイル実行
```

テストは `tmdb_client` と `cache` をモックするため、TMDb / DynamoDB への実接続なしで実行できる（`tests/conftest.py` 参照）。

### Frontend (from `frontend/`)

```bash
npm install
npm run dev        # Vite dev server, VITE_API_BASE_URL で参照先バックエンドを指定
npm run build       # tsc typecheck + vite build
```

## Architecture

**Request flow (prod):** ブラウザ → CloudFront → (`/api/*`以外) S3の静的ファイル、または (`/api/*`) ALB → ECS Fargate (FastAPI) → (cache-aside) DynamoDB → miss時のみ TMDb API。フロントの呼び出し先は `VITE_API_BASE_URL` で切り替える。本番は空にしてビルドするので相対パス（`/api/...`）になり、CloudFront の `/api/*` ビヘイビア（キャッシュ無効）が ALB へ転送する。ローカルは `http://localhost:8000` を直接呼び、バックエンドの CORS 全許可で通している（`vite.config.ts` にプロキシはない）。TMDbアクセストークンは Secrets Manager から ECS タスク起動時に注入され、環境変数として平文でコード・イメージ・CloudFormationイベント履歴に残らない。

**Backend (`backend/app/`):**
- `main.py` — FastAPI app、CORS、`/health`、`routers/search.py` を `/api` にマウント。lifespan で `cache.ensure_table_exists()` を呼び、テーブルがなければ作る（DynamoDB Local 用。本番は `infra/dynamodb.yml` が作る）
- `config.py` — `pydantic-settings` の `Settings`。`tmdb_access_token`, `tmdb_region`(既定`JP`), `tmdb_language`(既定`ja-JP`), `dynamodb_table_name`, `dynamodb_endpoint_url`(ローカル用), `aws_region`, `cache_ttl_seconds`(既定24時間) を読む。モジュール import 時に `settings = Settings()` を作るので、`TMDB_ACCESS_TOKEN` がないと import の時点で失敗する
- `schemas.py` — レスポンスの Pydantic モデル（`SearchResponse` / `SearchResultItem` / `Provider`）。フロントの `api/search.ts` の型と対応する
- `services/tmdb_client.py` — TMDb `/search/multi` と `/{movie|tv}/{id}/watch/providers` を叩く httpx 非同期クライアント。検索は `movie`/`tv` のみ残して上位8件に絞り、配信サービスは指定リージョンの `flatrate`（見放題）だけを返す
- `services/cache.py` — DynamoDB cache-aside。`get_cached(key)` / `put_cached(key, payload, ttl_seconds)`。payload は JSON 文字列で保存。DynamoDB の TTL 削除は遅れるため、`get_cached` が `expires_at` を自分でも確認する。boto3 クライアントはモジュール import 時に作られる
- `routers/search.py` — `GET /api/search?query=` 。リージョンはリクエストでは受け取らず、`settings.tmdb_region` を使う。キャッシュ確認 → miss なら TMDb 呼び出し → キャッシュ書き込み → レスポンス。キャッシュは2段で、検索結果（`search:multi:{query}`）と作品ごとの配信サービス（`providers:{media_type}:{id}:{region}`）を別キーで持つ。配信サービスは各作品について `asyncio.gather` で並列に取る

**Frontend (`frontend/src/`):**
- `api/search.ts` — バックエンドの `/api/search` を叩く fetch wrapper
- `components/SearchBar.tsx` / `ResultCard.tsx` — 検索フォームと結果カード（ポスター・タイトル・配信サービスバッジ）

**Infra (`infra/*.yml`, CloudFormation):** デプロイ順は `vpc` → `dynamodb` → `secrets` → `ecr` → (バックエンドイメージ push) → `ecs`（ALB込み） → `s3`（S3+CloudFront、`ecs`のALB出力をインポートするので最後）。`github-oidc`（GitHub Actions 用の OIDC プロバイダーとデプロイ用ロール `aws-streamfinder-github-actions`）はほかのスタックを参照せず、名前から ARN を組み立てて権限を絞っているので、いつ作ってもよい。スタック間は CloudFormation の Export / `Fn::ImportValue` でつながる。TMDb トークンはタスク定義の `Secrets` で Secrets Manager から注入する。詳細コマンドは README 参照、削除手順は `notes/teardown.md`（git の管理外）。

**CI/CD (`.github/workflows/`):** AWS の認証は OIDC。リポジトリの変数 `AWS_ROLE_ARN` のロールを `configure-aws-credentials` の `role-to-assume` で引き受ける（Secrets は使わない）。ロールの信頼ポリシーは `repo:takuya0824/aws-streamfinder:ref:refs/heads/main` だけを許すので、PR や main 以外のブランチからは AWS に触れない。`deploy-backend.yml` と `deploy-frontend.yml` は同じ形で、PR（`main`・`develop` 向け）ではテスト／ビルドだけを行い、main では `check-deploy-target` ジョブ（`if: github.ref == 'refs/heads/main'`）がデプロイ先を確かめる。`AWS_ROLE_ARN` がない、または ECS サービス（`aws ecs describe-services`）／s3 スタック（`describe-stacks`）がないときはデプロイのジョブをスキップし、ワークフローは失敗しない。それ以外のエラー（認証エラーなど）はスキップせずに失敗させる。バックエンドは `pytest` 通過時のみイメージを ECR に `latest` と commit SHA のタグで push し、`aws ecs update-service --force-new-deployment` で `services-stable` まで待つ。タスク定義は作り直さず同じリビジョンのまま再起動するだけなので、`ECRImageUri` パラメータに `:latest` タグの URI を渡している前提で新イメージが反映される。無停止になるのは `infra/ecs.yml` の `DeploymentConfiguration`（Min 100% / Max 200%）による。フロントエンドは `VITE_API_BASE_URL=""` でビルドし、s3 スタックの出力（`BucketName`・`DistributionId`）を読んで S3 へ sync し、CloudFront のキャッシュを削除する。`branch-policy.yml` は PR の向きとブランチ名を検査する（ルールセットがないので必須チェックではない）。

## Known compromises (see `notes/improvements.md` for full list)

意図的な簡略化であり見落としではない。指摘なく黙って直さないこと:
- ALB自体は HTTP のみ（CloudFront⇔ALB間は平文、ユーザー向けはCloudFrontがHTTPS終端）
- ECS タスクはパブリックサブネット配置、`DesiredCount: 1`
- リポジトリは非公開・無料プランのため、GitHub のルールセットと push protection は使えない（ブランチ運用の守りは手元の git hook と `branch-policy` だけ）。`delete_branch_on_merge` は、リリース PR のマージで develop が消えないよう無効にしている
- 認証・お気に入り・非同期ワーカー・通知は未実装（Phase 2、`notes/ARCHITECTURE.md` のロードマップ参照）
