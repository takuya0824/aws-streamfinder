# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

aws-streamfinder — 映画/ドラマのタイトルを検索し、どのサブスク配信サービス（Netflix, Amazon Prime Video, Disney+, Huluなど）で観られるかを表示するアプリ。React + TypeScript フロントエンド（S3 + CloudFront）、FastAPI バックエンド（ECS Fargate + ALB）、DynamoDB キャッシュ、CloudFormation で構築。データソースは TMDb API。AWS本番コンテナ運用の練習用プロジェクトなので、各AWSサービスの選定理由は必ず [ARCHITECTURE.md](./ARCHITECTURE.md) に追記・維持すること。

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

**Request flow (prod):** ブラウザ → CloudFront → (`/api/*`以外) S3の静的ファイル、または (`/api/*`) ALB → ECS Fargate (FastAPI) → (cache-aside) DynamoDB → miss時のみ TMDb API。フロントは相対パス（`/api/...`）で呼ぶため、ローカル(Vite dev)・本番(CloudFront)どちらでも同じコードで動く（aws-memoと同じ手法）。TMDbアクセストークンは Secrets Manager から ECS タスク起動時に注入され、環境変数として平文でコード・イメージ・CloudFormationイベント履歴に残らない。

**Backend (`backend/app/`):**
- `main.py` — FastAPI app、CORS、`/health`、`routers/search.py` を `/api` にマウント
- `config.py` — `pydantic-settings` の `Settings`。`tmdb_access_token`, `tmdb_region`(既定`JP`), `dynamodb_table_name`, `dynamodb_endpoint_url`(ローカル用), `aws_region` を読む
- `services/tmdb_client.py` — TMDb `/search/multi` と `/{movie|tv}/{id}/watch/providers` を叩く httpx 非同期クライアント
- `services/cache.py` — DynamoDB cache-aside。`get_cached(key)` / `put_cached(key, payload, ttl_seconds)`
- `routers/search.py` — `GET /api/search?query=` 。リージョンはリクエストでは受け取らず、`settings.tmdb_region` を使う。キャッシュ確認 → miss なら TMDb 呼び出し → キャッシュ書き込み → レスポンス

**Frontend (`frontend/src/`):**
- `api/search.ts` — バックエンドの `/api/search` を叩く fetch wrapper
- `components/SearchBar.tsx` / `ResultCard.tsx` — 検索フォームと結果カード（ポスター・タイトル・配信サービスバッジ）

**Infra (`infra/*.yml`, CloudFormation):** デプロイ順は `vpc` → `dynamodb` → `secrets` → `ecr` → (バックエンドイメージ push) → `ecs`（ALB込み） → `s3`（S3+CloudFront、`ecs`のALB出力をインポートするので最後）。詳細コマンドは README 参照。

## Known compromises (see ARCHITECTURE.md "今回省略した本番対応" for full list)

意図的な簡略化であり見落としではない。指摘なく黙って直さないこと:
- ALB自体は HTTP のみ（CloudFront⇔ALB間は平文、ユーザー向けはCloudFrontがHTTPS終端）
- ECS タスクはパブリックサブネット配置、`DesiredCount: 1`
- CI/CD は GitHub Actions（`.github/workflows/deploy-backend.yml`）で実装済み。AWS認証はIAMユーザーの長期アクセスキー（GitHub Secrets）であり、OIDC化は未対応
- 認証・お気に入り・非同期ワーカー・通知は未実装（Phase 2、ARCHITECTURE.md のロードマップ参照）
