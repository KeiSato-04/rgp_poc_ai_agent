import { fetchAuthSession, getCurrentUser } from 'aws-amplify/auth'

/**
 * 現在のユーザー情報を取得する
 */
export async function getCurrentUserInfo() {
  try {
    const user = await getCurrentUser()
    const session = await fetchAuthSession()
    const attributes = session.tokens?.idToken?.payload || {}
    return {
      userId: user.userId,
      username: user.username,
      email: attributes.email,
      name: attributes.name || attributes.email,
    }
  } catch {
    return null
  }
}

/**
 * 認証済みかどうかを確認する
 */
export async function isAuthenticated() {
  try {
    await getCurrentUser()
    return true
  } catch {
    return false
  }
}

/**
 * 現在の Cognito ID トークン (JWT) を取得する
 */
export async function getAuthToken() {
  const session = await fetchAuthSession()
  return session.tokens?.idToken?.toString() || null
}
