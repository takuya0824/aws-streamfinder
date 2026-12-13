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

**Infra (`infra/*.yml`, CloudFormation):** デプロイ順は `vpc` → `dynamodb` → `secrets` → `ecr` → (バックエンドイメージ push) → `ecs`（ALB込み） → `s3`（S3+CloudFront、`ecs`のALB出力をインポートするので最後）。スタック間は CloudFormation の Export / `Fn::ImportValue` でつながる。TMDb トークンはタスク定義の `Secrets` で Secrets Manager から注入する。詳細コマンドは README 参照。

**CI/CD (`.github/workflows/deploy-backend.yml`):** `main`・`develop` への PR（`backend/**` の変更）では `pytest` だけを実行する。デプロイは main だけに限っており（`check-deploy-target` ジョブの `if: github.ref == 'refs/heads/main'`）、さらに `check-deploy-target` が GitHub Secrets の AWS の認証情報と ECS サービス（`aws ecs describe-services`）があるかを確かめ、なければ `build-and-deploy` をスキップする。AWS のスタックを削除しているあいだもワークフローは失敗しない。認証エラーなど、クラスターがない以外のエラーはスキップせずに失敗させる。`main` の `backend/**` への push（または main での手動実行）で `pytest` → 通過時のみイメージをビルドして ECR に `latest` と commit SHA のタグで push → `aws ecs update-service --force-new-deployment` で `services-stable` まで待つ。タスク定義は作り直さず同じリビジョンのまま再起動するだけなので、`infra/ecs.yml` の `ECRImageUri` パラメータに `:latest` タグの URI を渡している前提で新イメージが反映される。無停止になるのは `infra/ecs.yml` の `DeploymentConfiguration`（Min 100% / Max 200%）による。フロントエンドのデプロイは自動化されておらず、README の手順で手動で行う。

## Known compromises (see `notes/improvements.md` for full list)

意図的な簡略化であり見落としではない。指摘なく黙って直さないこと:
- ALB自体は HTTP のみ（CloudFront⇔ALB間は平文、ユーザー向けはCloudFrontがHTTPS終端）
- ECS タスクはパブリックサブネット配置、`DesiredCount: 1`
- CI/CD は GitHub Actions（`.github/workflows/deploy-backend.yml`）で実装済み。AWS認証はIAMユーザーの長期アクセスキー（GitHub Secrets）であり、OIDC化は未対応
- 認証・お気に入り・非同期ワーカー・通知は未実装（Phase 2、`notes/ARCHITECTURE.md` のロードマップ参照）
