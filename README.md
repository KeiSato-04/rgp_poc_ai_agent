# 社内AI Agent (Knowledge Hub)

AWS Bedrock + Knowledge Base + 自前ホスト SearXNG を組み合わせた、スコープ分離型の社内AIアシスタントです。

## アーキテクチャ概要

```
ユーザー (Cognito 認証)
  │
  ▼
Route 53 (sato.study.rgp-lab.xyz) → WAF → CloudFront
  ├── S3 (React SPA / Vite + Tailwind)
  └── API Gateway (HTTP API / JWT)
        │
        ├── Lambda: chat_handler  ──▶ searchScope に応じて分岐
        │     ├─ manual / personnel / orders → Bedrock Agent A
        │     │     └─ Knowledge Base (Titan Embed v2 → OpenSearch Serverless)
        │     │           └─ S3 (社内文書: マニュアル / 人材プロファイル / 納品書)
        │     └─ web → Bedrock Agent B
        │           └─ Action Group → Lambda: web_search
        │                 └─ SearXNG (ECS Fargate, Cloud Map: searxng.ai-agent.local)
        │
        ├── Lambda: document_manager   (S3 文書 CRUD)
        ├── Lambda: kb_sync            (S3 → KB 差分インジェスト)
        ├── Lambda: notification_handler (SES / Slack / Teams)
        ├── Lambda: pptx_processor     (PPTX → Markdown / PDF)
        ├── Lambda: manual_metadata    (manual S3 への topic メタデータ付与)
        └── Lambda: delivery_metadata  (delivery S3 への構造化サイドカー生成)

DynamoDB: conversations, messages (90日 TTL)
EventBridge: chat_handler を 4 分間隔で warmup ping
```

### 主要な設計ポイント

- **スコープ分離**: `manual` / `personnel` / `orders` / `web` の4スコープでフロントが Agent を切り替え。Knowledge Base 側は metadata filter (`category`, `topic`, `prefecture`, `modelNumber`, `personName`) で精度を担保。
- **SearXNG 自前ホスト**: 商用検索 API (Tavily / SerpAPI / Google CSE) ゼロ依存。ECS Fargate で SearXNG を常駐稼働し、Lambda から Cloud Map DNS で接続。
- **コールドスタート対策**: EventBridge で 4 分毎に `{warmup: true}` を送り、chat_handler を温める。Bedrock Agent VPC Endpoint も同時に温まる。
- **多段フォールバック (web_search)**: SearXNG → DDG html → DDG lite → Bing → (キーがあれば) Tavily / SerpAPI / Google CSE。
- **引用後処理フィルタ**: 回答本文に出てこない引用は除外し、スコープ間混入や型番違いマニュアルの誤表示を抑止。

## 前提条件

- AWS CLI v2 + SSO 設定済み
- Terraform >= 1.5
- Python >= 3.10 (`boto3`)
- Node.js >= 18

## デプロイ手順

### 1. AWS SSO ログイン

```bash
aws sso login --profile <your-profile>
```

### 2. 変数の設定

`terraform/variables.tf` の以下を環境に合わせて変更してください:

| 変数 | 用途 | 例 |
|------|------|----|
| `aws_profile` | AWS CLI プロファイル | `AWSStudy` |
| `aws_region` | デプロイリージョン | `ap-northeast-1` |
| `project_name` | リソース名プレフィックス | `ai-agent` |
| `environment` | 環境名 | `study` / `prod` |
| `domain_name` | 親ドメイン | `study.rgp-lab.xyz` |
| `subdomain` | サブドメイン | `sato` |
| `document_bucket_name` | 文書 S3 バケット | `<owner>-agent-document` |
| `frontend_bucket_name` | フロント S3 バケット | `<owner>-agent-frontend` |
| `waf_allowed_ip_list` | WAF 許可 IP | `["x.x.x.x/32"]` |

### 3. Terraform 初期化・適用

```bash
cd terraform
terraform init
terraform plan
terraform apply   # 約20〜30分 (ACM / KB / OpenSearch / ECS で時間がかかる)
```

### 4. Bedrock モデルアクセス有効化

AWS コンソール → Bedrock → Model access で以下を有効化:

- Anthropic Claude Sonnet 4.5 (or Claude 3.5 Sonnet v2)
- Anthropic Claude Haiku 4.5 (suggestions 用)
- Amazon Titan Embed Text v2

### 5. NS 委任 (独自ドメイン使用時)

```bash
terraform output route53_name_servers
```

親ドメイン管理者にこの NS レコードを登録してもらう。

### 6. OpenSearch インデックス作成

IAM 伝播後、以下を実行:

```bash
cd terraform/scripts
python create_opensearch_index.py
```

### 7. フロントエンドのビルド・デプロイ

```bash
cd frontend
cp .env.example .env  # terraform output の値で埋める
npm install
npm run build

BUCKET=$(cd ../terraform && terraform output -raw frontend_bucket_name)
DIST_ID=$(cd ../terraform && terraform output -raw cloudfront_distribution_id)
aws s3 sync dist/ s3://$BUCKET/ --delete
aws cloudfront create-invalidation --distribution-id $DIST_ID --paths "/*"
```

### 8. 文書アップロード

```bash
DOC=$(cd terraform && terraform output -raw document_bucket_name)
aws s3 cp ./manuals/就業規則.pdf       s3://$DOC/manual/
aws s3 cp ./personnel/佐藤慧.pptx       s3://$DOC/pptx-source/
aws s3 cp ./delivery/delivery_01.pdf   s3://$DOC/delivery/
```

S3 イベント → `kb_sync` / `pptx_processor` / `manual_metadata` / `delivery_metadata` が自動でメタデータ付与とインジェストを行います。

## プロジェクト構成

```
Agent/
├── architecture.drawio
├── README.md
├── frontend/                    # React + Vite + Tailwind
│   └── src/
│       ├── components/          # ChatArea, Sidebar, DocumentPanel, ...
│       ├── pages/LoginPage.jsx
│       └── services/api.js, auth.js
└── terraform/
    ├── providers.tf / variables.tf / locals.tf / outputs.tf
    ├── vpc.tf                   # VPC / Subnet / NAT / VPC Endpoints
    ├── s3.tf / dynamodb.tf
    ├── cognito.tf / iam.tf / waf.tf
    ├── acm.tf / route53.tf / cloudfront.tf
    ├── opensearch.tf            # OpenSearch Serverless (KB Vector Store)
    ├── bedrock.tf               # Knowledge Base + Agent A / Agent B
    ├── api_gateway.tf
    ├── lambda.tf                # 8 Lambda + EventBridge warmup
    ├── searxng.tf               # ECS Fargate + Cloud Map
    ├── lambda_src/
    │   ├── chat_handler/        # スコープ別 Agent 呼び分け・引用後処理
    │   ├── web_search/          # Agent B Action Group (SearXNG + 多段FB)
    │   ├── document_manager/    # 文書 CRUD
    │   ├── kb_sync/             # KB 差分インジェスト
    │   ├── pptx_processor/      # pptx → md / pdf
    │   ├── manual_metadata/     # マニュアル topic 付与
    │   ├── delivery_metadata/   # 納品書 構造化
    │   └── notification_handler/
    └── scripts/create_opensearch_index.py
```

## 機能一覧

| スコープ | 用途 | 経路 |
|----------|------|------|
| 社内マニュアル | 就業規則・経費精算・出張・各種手順書 | Agent A + KB filter (`category=manual`, `topic`) |
| 人材検索 | 社員プロファイル・スキル・所属 | Agent A + KB filter (`category=personnel`, `personName`) |
| 注文検索 | 納品書・型番マニュアル | Agent A + KB filter (`category=order`, `prefecture`, `modelNumber`) |
| Web 検索 | 社外情報のリアルタイム検索 | Agent B → web_search Lambda → SearXNG |

## 運用 Tips

- **Knowledge Base への再インジェスト**: S3 オブジェクト更新だけでは差分が検出されないことがあります。`aws bedrock-agent start-ingestion-job` を手動実行するか、`kb_sync` を呼び出してください。
- **ECS タスクの再起動**: `terraform apply -replace=aws_ecs_service.searxng` で SearXNG コンテナを再作成できます。
- **コスト**: OpenSearch Serverless が最小 OCU で月 $50 前後、ECS Fargate (1 タスク 0.25vCPU/0.5GB) が月 $7 前後。

## トラブルシューティング

### 「Bedrock Agent invocation failed」と出る

- IAM ロール `<prefix>-bedrock-agent-role` に Knowledge Base / FoundationModel の `bedrock:InvokeModel*` が付いているか確認。
- VPC Endpoint `bedrock-runtime` / `bedrock-agent-runtime` が private_internal subnet に存在するか確認。

### Web 検索が 0 件になる

- ECS Service `<prefix>-searxng` が RUNNING で 1/1 か確認。
- Lambda `<prefix>-web-search` の SG egress に SearXNG SG (port 8080) が許可されているか確認。

### コールドスタートが遅い

- EventBridge Rule `<prefix>-chat-handler-warmup` が ENABLED か確認。`{warmup: true}` で `lambda_handler` 冒頭が早期リターンします。

---

Managed by Terraform | Region: ap-northeast-1
