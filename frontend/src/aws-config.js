/**
 * AWS 設定ファイル
 *
 * ローカル開発:
 *   npm run dev → Vite プロキシが /api/* を API Gateway に転送
 *   VITE_API_ENDPOINT は不要 (.env.local 参照)
 *
 * 本番 (CloudFront):
 *   apiEndpoint = '' (相対パス) → CloudFront が /api/* を API Gateway に転送
 *   VITE_API_ENDPOINT は不要
 */

const awsConfig = {
  // 常に空文字 (相対パス) を使用
  // ローカル: Vite プロキシが /api/* → API Gateway へ転送
  // 本番:     CloudFront が /api/* → API Gateway (origin_path=/prod) へ転送
  apiEndpoint: import.meta.env.VITE_API_ENDPOINT || '',

  region: import.meta.env.VITE_AWS_REGION || 'ap-northeast-1',
}

export default awsConfig
