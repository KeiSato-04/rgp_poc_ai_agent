import React, { useState } from 'react'
import { signIn, signUp, confirmSignUp, resendSignUpCode, resetPassword, confirmResetPassword } from 'aws-amplify/auth'
import { Brain, Eye, EyeOff, Loader2, ArrowLeft, Mail } from 'lucide-react'

const VIEWS = {
  LOGIN: 'login',
  REGISTER: 'register',
  CONFIRM: 'confirm',
  FORGOT: 'forgot',
  RESET: 'reset',
}

function LoginPage({ onLogin }) {
  const [view, setView] = useState(VIEWS.LOGIN)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [pendingEmail, setPendingEmail] = useState('')

  const [formData, setFormData] = useState({
    email: '',
    password: '',
    confirmPassword: '',
    confirmationCode: '',
    name: '',
  })

  const update = (key, value) => {
    setFormData(prev => ({ ...prev, [key]: value }))
    setError('')
  }

  const handleLogin = async (e) => {
    e.preventDefault()
    if (!formData.email || !formData.password) {
      setError('メールアドレスとパスワードを入力してください')
      return
    }

    setLoading(true)
    setError('')
    try {
      const result = await signIn({ username: formData.email, password: formData.password })
      if (result.isSignedIn) {
        onLogin(result)
      } else if (result.nextStep?.signInStep === 'CONFIRM_SIGN_UP') {
        setPendingEmail(formData.email)
        setView(VIEWS.CONFIRM)
      }
    } catch (err) {
      const msg = translateAuthError(err.name || err.message)
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async (e) => {
    e.preventDefault()
    if (!formData.email || !formData.password) {
      setError('全ての必須項目を入力してください')
      return
    }
    if (formData.password !== formData.confirmPassword) {
      setError('パスワードが一致しません')
      return
    }
    if (formData.password.length < 8) {
      setError('パスワードは8文字以上で設定してください')
      return
    }

    setLoading(true)
    setError('')
    try {
      await signUp({
        username: formData.email,
        password: formData.password,
        options: {
          userAttributes: {
            email: formData.email,
            name: formData.name || formData.email.split('@')[0],
          },
        },
      })
      setPendingEmail(formData.email)
      setView(VIEWS.CONFIRM)
      setSuccess('確認コードをメールで送信しました')
    } catch (err) {
      setError(translateAuthError(err.name || err.message))
    } finally {
      setLoading(false)
    }
  }

  const handleConfirm = async (e) => {
    e.preventDefault()
    if (!formData.confirmationCode) {
      setError('確認コードを入力してください')
      return
    }

    setLoading(true)
    setError('')
    try {
      await confirmSignUp({ username: pendingEmail, confirmationCode: formData.confirmationCode })
      setSuccess('アカウントが確認されました。ログインしてください。')
      setView(VIEWS.LOGIN)
      setFormData(prev => ({ ...prev, confirmationCode: '' }))
    } catch (err) {
      setError(translateAuthError(err.name || err.message))
    } finally {
      setLoading(false)
    }
  }

  const handleResendCode = async () => {
    try {
      await resendSignUpCode({ username: pendingEmail })
      setSuccess('確認コードを再送信しました')
    } catch (err) {
      setError('コードの再送信に失敗しました')
    }
  }

  const handleForgotPassword = async (e) => {
    e.preventDefault()
    if (!formData.email) {
      setError('メールアドレスを入力してください')
      return
    }

    setLoading(true)
    setError('')
    try {
      await resetPassword({ username: formData.email })
      setPendingEmail(formData.email)
      setView(VIEWS.RESET)
      setSuccess('リセットコードをメールで送信しました')
    } catch (err) {
      setError(translateAuthError(err.name || err.message))
    } finally {
      setLoading(false)
    }
  }

  const handleResetPassword = async (e) => {
    e.preventDefault()
    if (!formData.confirmationCode || !formData.password) {
      setError('全ての項目を入力してください')
      return
    }

    setLoading(true)
    setError('')
    try {
      await confirmResetPassword({
        username: pendingEmail,
        confirmationCode: formData.confirmationCode,
        newPassword: formData.password,
      })
      setSuccess('パスワードを変更しました。新しいパスワードでログインしてください。')
      setView(VIEWS.LOGIN)
    } catch (err) {
      setError(translateAuthError(err.name || err.message))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-surface-900 flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        {/* ロゴ */}
        <div className="text-center mb-8">
          <div className="w-16 h-16 bg-brand-600 rounded-2xl flex items-center justify-center mx-auto mb-4 shadow-xl shadow-brand-900/50">
            <Brain size={32} className="text-white" />
          </div>
          <h1 className="text-2xl font-bold text-white">社内AIアシスタント</h1>
          <p className="text-surface-400 text-sm mt-1">Knowledge Hub for {'{your company}'}</p>
        </div>

        {/* カード */}
        <div className="bg-surface-800 border border-surface-700 rounded-2xl p-8 shadow-2xl">
          {/* タイトル */}
          <div className="flex items-center gap-3 mb-6">
            {view !== VIEWS.LOGIN && (
              <button
                onClick={() => { setView(VIEWS.LOGIN); setError(''); setSuccess('') }}
                className="p-1.5 rounded-lg text-surface-400 hover:text-white hover:bg-surface-700 transition-colors"
              >
                <ArrowLeft size={16} />
              </button>
            )}
            <h2 className="text-lg font-semibold text-white">
              {view === VIEWS.LOGIN && 'ログイン'}
              {view === VIEWS.REGISTER && 'アカウント作成'}
              {view === VIEWS.CONFIRM && 'メール確認'}
              {view === VIEWS.FORGOT && 'パスワードリセット'}
              {view === VIEWS.RESET && '新しいパスワード設定'}
            </h2>
          </div>

          {/* エラー・成功メッセージ */}
          {error && (
            <div className="mb-4 px-4 py-3 bg-red-900/30 border border-red-700/50 rounded-xl text-sm text-red-300">
              {error}
            </div>
          )}
          {success && (
            <div className="mb-4 px-4 py-3 bg-green-900/30 border border-green-700/50 rounded-xl text-sm text-green-300">
              {success}
            </div>
          )}

          {/* ログインフォーム */}
          {view === VIEWS.LOGIN && (
            <form onSubmit={handleLogin} className="space-y-4">
              <InputField
                label="メールアドレス"
                type="email"
                value={formData.email}
                onChange={v => update('email', v)}
                placeholder="your@email.com"
                icon={<Mail size={16} />}
              />
              <InputField
                label="パスワード"
                type={showPassword ? 'text' : 'password'}
                value={formData.password}
                onChange={v => update('password', v)}
                placeholder="••••••••"
                rightElement={
                  <button type="button" onClick={() => setShowPassword(v => !v)}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                }
              />
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={() => setView(VIEWS.FORGOT)}
                  className="text-xs text-brand-400 hover:text-brand-300 transition-colors"
                >
                  パスワードを忘れた場合
                </button>
              </div>
              <SubmitButton loading={loading} label="ログイン" />
              <div className="text-center mt-4">
                <span className="text-xs text-surface-500">アカウントをお持ちでない場合 </span>
                <button
                  type="button"
                  onClick={() => { setView(VIEWS.REGISTER); setError(''); setSuccess('') }}
                  className="text-xs text-brand-400 hover:text-brand-300 transition-colors"
                >
                  新規登録
                </button>
              </div>
            </form>
          )}

          {/* 新規登録フォーム */}
          {view === VIEWS.REGISTER && (
            <form onSubmit={handleRegister} className="space-y-4">
              <InputField
                label="お名前 (任意)"
                type="text"
                value={formData.name}
                onChange={v => update('name', v)}
                placeholder="山田 太郎"
              />
              <InputField
                label="メールアドレス"
                type="email"
                value={formData.email}
                onChange={v => update('email', v)}
                placeholder="your@email.com"
              />
              <InputField
                label="パスワード"
                type={showPassword ? 'text' : 'password'}
                value={formData.password}
                onChange={v => update('password', v)}
                placeholder="8文字以上"
                rightElement={
                  <button type="button" onClick={() => setShowPassword(v => !v)}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                }
              />
              <InputField
                label="パスワード確認"
                type="password"
                value={formData.confirmPassword}
                onChange={v => update('confirmPassword', v)}
                placeholder="••••••••"
              />
              <SubmitButton loading={loading} label="アカウント作成" />
            </form>
          )}

          {/* 確認コードフォーム */}
          {view === VIEWS.CONFIRM && (
            <form onSubmit={handleConfirm} className="space-y-4">
              <p className="text-sm text-surface-400">
                <span className="text-white">{pendingEmail}</span> に確認コードを送信しました。
              </p>
              <InputField
                label="確認コード"
                type="text"
                value={formData.confirmationCode}
                onChange={v => update('confirmationCode', v)}
                placeholder="123456"
              />
              <SubmitButton loading={loading} label="確認" />
              <div className="text-center">
                <button type="button" onClick={handleResendCode} className="text-xs text-brand-400 hover:text-brand-300">
                  コードを再送信
                </button>
              </div>
            </form>
          )}

          {/* パスワードリセットフォーム */}
          {view === VIEWS.FORGOT && (
            <form onSubmit={handleForgotPassword} className="space-y-4">
              <InputField
                label="メールアドレス"
                type="email"
                value={formData.email}
                onChange={v => update('email', v)}
                placeholder="your@email.com"
              />
              <SubmitButton loading={loading} label="リセットコードを送信" />
            </form>
          )}

          {/* 新パスワード設定 */}
          {view === VIEWS.RESET && (
            <form onSubmit={handleResetPassword} className="space-y-4">
              <InputField
                label="確認コード"
                type="text"
                value={formData.confirmationCode}
                onChange={v => update('confirmationCode', v)}
                placeholder="123456"
              />
              <InputField
                label="新しいパスワード"
                type={showPassword ? 'text' : 'password'}
                value={formData.password}
                onChange={v => update('password', v)}
                placeholder="8文字以上"
                rightElement={
                  <button type="button" onClick={() => setShowPassword(v => !v)}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                }
              />
              <SubmitButton loading={loading} label="パスワードを変更" />
            </form>
          )}
        </div>

        <p className="text-center text-xs text-surface-600 mt-6">
          社内利用専用 | Powered by Amazon Bedrock
        </p>
      </div>
    </div>
  )
}

function InputField({ label, type, value, onChange, placeholder, icon, rightElement }) {
  return (
    <div>
      <label className="block text-xs font-medium text-surface-300 mb-1.5">{label}</label>
      <div className="relative">
        {icon && (
          <div className="absolute left-3 top-1/2 -translate-y-1/2 text-surface-500">{icon}</div>
        )}
        <input
          type={type}
          value={value}
          onChange={e => onChange(e.target.value)}
          placeholder={placeholder}
          className={`
            w-full bg-surface-700 border border-surface-600 rounded-xl text-white text-sm
            focus:border-brand-500 focus:outline-none placeholder-surface-500 transition-colors
            ${icon ? 'pl-10' : 'pl-4'} ${rightElement ? 'pr-10' : 'pr-4'} py-3
          `}
        />
        {rightElement && (
          <div className="absolute right-3 top-1/2 -translate-y-1/2 text-surface-500 hover:text-white transition-colors">
            {rightElement}
          </div>
        )}
      </div>
    </div>
  )
}

function SubmitButton({ loading, label }) {
  return (
    <button
      type="submit"
      disabled={loading}
      className="w-full flex items-center justify-center gap-2 py-3 bg-brand-600 hover:bg-brand-700 disabled:bg-brand-800 rounded-xl text-sm font-semibold text-white transition-colors mt-2"
    >
      {loading && <Loader2 size={16} className="animate-spin" />}
      {label}
    </button>
  )
}

function translateAuthError(errorNameOrMessage) {
  const map = {
    UserNotFoundException: 'メールアドレスが見つかりません',
    NotAuthorizedException: 'メールアドレスまたはパスワードが正しくありません',
    UsernameExistsException: 'このメールアドレスは既に登録されています',
    CodeMismatchException: '確認コードが正しくありません',
    ExpiredCodeException: '確認コードの有効期限が切れています',
    LimitExceededException: '試行回数が多すぎます。しばらく待ってから再試行してください',
    InvalidParameterException: '入力内容を確認してください',
    InvalidPasswordException: 'パスワードの形式が正しくありません（8文字以上、大文字・小文字・数字を含む）',
  }
  return map[errorNameOrMessage] || 'エラーが発生しました。しばらく待ってから再試行してください'
}

export default LoginPage
