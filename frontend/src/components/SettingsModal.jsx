import React, { useEffect, useState } from 'react'
import { X, User, Bell, Save, Mail, MessageSquare, Users2, ShieldCheck, Loader2, AlertCircle, CheckCircle2 } from 'lucide-react'
import { apiClient } from '../services/api.js'

const TABS = [
  { id: 'profile', label: 'プロフィール', icon: User },
  { id: 'notification', label: '通知設定', icon: Bell },
]

function SettingsModal({ isOpen, onClose, userProfile, onUserProfileChange, notificationConfig, onNotificationConfigChange }) {
  const [activeTab, setActiveTab] = useState('profile')
  const [saved, setSaved] = useState(false)

  if (!isOpen) return null

  const handleSave = () => {
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
    onClose()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="bg-surface-900 border border-surface-700 rounded-2xl w-full max-w-lg mx-4 shadow-2xl">
        {/* ヘッダー */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-surface-800">
          <h2 className="text-base font-semibold text-white">設定</h2>
          <button onClick={onClose} className="p-1.5 text-surface-400 hover:text-white rounded-lg hover:bg-surface-800 transition-colors">
            <X size={18} />
          </button>
        </div>

        {/* タブ */}
        <div className="flex border-b border-surface-800 px-6">
          {TABS.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 py-3 px-4 text-sm border-b-2 transition-colors -mb-px ${
                activeTab === tab.id
                  ? 'border-brand-500 text-brand-400'
                  : 'border-transparent text-surface-400 hover:text-white'
              }`}
            >
              <tab.icon size={15} />
              {tab.label}
            </button>
          ))}
        </div>

        {/* コンテンツ */}
        <div className="px-6 py-5 space-y-4 max-h-96 overflow-y-auto">
          {activeTab === 'profile' && (
            <ProfileTab userProfile={userProfile} onChange={onUserProfileChange} />
          )}
          {activeTab === 'notification' && (
            <NotificationTab config={notificationConfig} onChange={onNotificationConfigChange} />
          )}
        </div>

        {/* フッター */}
        <div className="flex justify-end gap-3 px-6 py-4 border-t border-surface-800">
          <button onClick={onClose} className="px-4 py-2 text-sm text-surface-400 hover:text-white transition-colors">
            キャンセル
          </button>
          <button
            onClick={handleSave}
            className="flex items-center gap-2 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-sm rounded-lg transition-colors"
          >
            <Save size={15} />
            {saved ? '保存しました ✓' : '保存'}
          </button>
        </div>
      </div>
    </div>
  )
}

function ProfileTab({ userProfile, onChange }) {
  const update = (key, value) => onChange(prev => ({ ...prev, [key]: value }))

  return (
    <div className="space-y-4">
      <p className="text-xs text-surface-400">
        プロフィール情報はAIの回答をパーソナライズするために使用されます。
      </p>

      <Field label="お名前">
        <input
          type="text"
          value={userProfile.name || ''}
          onChange={e => update('name', e.target.value)}
          placeholder="例: 田中 太郎"
          className="field-input"
        />
      </Field>

      <Field label="役職・職種">
        <input
          type="text"
          value={userProfile.role || ''}
          onChange={e => update('role', e.target.value)}
          placeholder="例: 営業部 マネージャー"
          className="field-input"
        />
      </Field>

      <Field label="部署">
        <input
          type="text"
          value={userProfile.department || ''}
          onChange={e => update('department', e.target.value)}
          placeholder="例: 営業本部 第一営業部"
          className="field-input"
        />
      </Field>

      <Field label="AIへの追加コンテキスト" hint="AIが考慮すべき業務上の背景・制約など">
        <textarea
          value={userProfile.context || ''}
          onChange={e => update('context', e.target.value)}
          placeholder="例: 新入社員向けの説明を心がけてください。専門用語はわかりやすく解説してください。"
          rows={3}
          className="field-input resize-none"
        />
      </Field>
    </div>
  )
}

function NotificationTab({ config, onChange }) {
  const update = (key, value) => onChange(prev => ({ ...prev, [key]: value }))
  const email = (config.email || '').trim()
  const [verifyState, setVerifyState] = useState({ status: null, loading: false, message: '' })

  // メールアドレス入力時に検証ステータスをチェック (debounce 600ms)
  useEffect(() => {
    if (!email || !email.includes('@')) {
      setVerifyState({ status: null, loading: false, message: '' })
      return
    }
    const t = setTimeout(async () => {
      try {
        const res = await apiClient.getEmailVerification(email)
        setVerifyState({ status: res.status, loading: false, message: '' })
      } catch (e) {
        setVerifyState({ status: null, loading: false, message: '' })
      }
    }, 600)
    return () => clearTimeout(t)
  }, [email])

  const handleVerify = async () => {
    if (!email || !email.includes('@')) {
      setVerifyState({ status: null, loading: false, message: '有効なメールアドレスを入力してください' })
      return
    }
    setVerifyState({ status: null, loading: true, message: '' })
    try {
      const res = await apiClient.verifyEmail(email)
      setVerifyState({ status: res.status || 'Pending', loading: false, message: res.message || '' })
    } catch (e) {
      setVerifyState({ status: null, loading: false, message: e.message || '検証メールの送信に失敗しました' })
    }
  }

  return (
    <div className="space-y-5">
      <p className="text-xs text-surface-400">
        AIの回答をメール・Slack・Teamsに転送できます。各サービスのWebhook URLまたはメールアドレスを設定してください。
      </p>

      {/* メール */}
      <div className="space-y-2">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <Mail size={15} className="text-blue-400" />
          メール (SES)
        </div>
        <Field label="送信先メールアドレス" hint="初回は「検証メールを送る」→ 受信メールのリンクをクリックすると送信可能になります">
          <input
            type="email"
            value={config.email || ''}
            onChange={e => update('email', e.target.value)}
            placeholder="your@email.com"
            className="field-input"
          />
        </Field>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={handleVerify}
            disabled={verifyState.loading || !email}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {verifyState.loading ? <Loader2 size={12} className="animate-spin" /> : <ShieldCheck size={12} />}
            検証メールを送る
          </button>
          {verifyState.status === 'Success' && (
            <span className="inline-flex items-center gap-1 text-xs text-green-400">
              <CheckCircle2 size={12} /> 検証済み —— 送信可能
            </span>
          )}
          {verifyState.status && verifyState.status !== 'Success' && (
            <span className="inline-flex items-center gap-1 text-xs text-amber-400">
              <AlertCircle size={12} /> {verifyState.status === 'Pending' ? '検証メール送信済 —— 受信トレイを確認' : `状態: ${verifyState.status}`}
            </span>
          )}
        </div>
        {verifyState.message && (
          <p className="text-xs text-surface-400 mt-1">{verifyState.message}</p>
        )}
      </div>

      {/* Slack */}
      <div className="space-y-2">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <MessageSquare size={15} className="text-green-400" />
          Slack
        </div>
        <Field label="Incoming Webhook URL" hint="Slack App → Incoming Webhooks で取得">
          <input
            type="url"
            value={config.slackWebhook || ''}
            onChange={e => update('slackWebhook', e.target.value)}
            placeholder="https://hooks.slack.com/services/..."
            className="field-input"
          />
        </Field>
      </div>

      {/* Teams */}
      <div className="space-y-2">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <Users2 size={15} className="text-purple-400" />
          Microsoft Teams
        </div>
        <Field label="Incoming Webhook URL" hint="チャンネル → コネクタ → Incoming Webhook で取得">
          <input
            type="url"
            value={config.teamsWebhook || ''}
            onChange={e => update('teamsWebhook', e.target.value)}
            placeholder="https://outlook.office.com/webhook/..."
            className="field-input"
          />
        </Field>
      </div>
    </div>
  )
}

function Field({ label, hint, children }) {
  return (
    <div className="space-y-1.5">
      <div>
        <label className="text-xs font-medium text-surface-300">{label}</label>
        {hint && <p className="text-xs text-surface-500 mt-0.5">{hint}</p>}
      </div>
      {children}
    </div>
  )
}

export default SettingsModal
