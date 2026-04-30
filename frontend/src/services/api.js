import awsConfig from '../aws-config.js'

const API_BASE = awsConfig.apiEndpoint

async function request(method, path, body = null, { retryOn503 = false } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const options = { method, headers }
  if (body !== null) options.body = JSON.stringify(body)

  let response = await fetch(`${API_BASE}${path}`, options)
  // Bedrock Agent タイムアウトに伴う 503/504 は一度だけ再試行
  if (retryOn503 && (response.status === 503 || response.status === 504)) {
    await new Promise((r) => setTimeout(r, 1500))
    response = await fetch(`${API_BASE}${path}`, options)
  }
  if (!response.ok) {
    let errorMessage = `API Error: ${response.status}`
    try {
      const errorData = await response.json()
      errorMessage = errorData.error || errorMessage
    } catch {}
    throw new Error(errorMessage)
  }
  return response.json()
}

export const apiClient = {
  sendMessage: ({ message, sessionId, conversationId, title, settings, userProfile }) =>
    request('POST', '/api/chat', {
      message,
      sessionId,
      conversationId,
      title,
      modelId: settings?.modelId,
      mode: settings?.mode,
      temperature: settings?.temperature,
      maxTokens: settings?.maxTokens,
      searchScope: settings?.searchScope,
      userProfile: userProfile || {},
    }, { retryOn503: true }),

  getConversations: () => request('GET', '/api/conversations'),

  getMessages: (conversationId) =>
    request('GET', `/api/conversations/${conversationId}/messages`),

  deleteConversation: (conversationId) =>
    request('DELETE', `/api/conversations/${conversationId}`),

  getDocuments: () => request('GET', '/api/documents'),

  uploadDocument: ({ fileName, fileContent, contentType, category }) =>
    request('POST', '/api/documents', { fileName, fileContent, contentType, category }),

  deleteDocument: (fileName) =>
    request('DELETE', `/api/documents/${fileName}`),

  /**
   * S3 オブジェクトの presigned URL を取得 (PDF 表示用)
   */
  getDocumentUrl: (key) =>
    request('GET', `/api/documents/url?key=${encodeURIComponent(key)}`),

  /**
   * 通知を送信 (メール / Slack / Teams)
   */
  notify: ({ type, content, subject, config }) =>
    request('POST', '/api/notify', { type, content, subject, config }),

  /**
   * 指定アドレスに SES 検証メールを送る (サンドボックス対応)
   */
  verifyEmail: (email) => request('POST', '/api/notify-verify', { email }),

  /**
   * 指定アドレスの SES 検証ステータスを取得
   * 返却: { email, status: "Success" | "Pending" | "NotStarted" | ... }
   */
  getEmailVerification: (email) =>
    request('GET', `/api/notify-verify?email=${encodeURIComponent(email)}`),
}
