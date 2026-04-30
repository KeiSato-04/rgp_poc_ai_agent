import React, { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  MessageSquare, Plus, Trash2, ChevronLeft, ChevronRight,
  Settings, Sliders, ChevronDown, ChevronUp,
  Brain, Thermometer, Hash, Globe, BookOpen, Package, Users, Sun, Moon,
} from 'lucide-react'
import { apiClient } from '../services/api.js'
import { formatDistanceToNow } from 'date-fns'
import { ja } from 'date-fns/locale'

const MODELS = [
  { id: 'anthropic.claude-3-5-sonnet-20241022-v2:0', label: 'Claude 3.5 Sonnet v2', desc: '高精度・推奨' },
  { id: 'anthropic.claude-3-5-haiku-20241022-v1:0', label: 'Claude 3.5 Haiku', desc: '高速・軽量' },
  { id: 'anthropic.claude-3-sonnet-20240229-v1:0', label: 'Claude 3 Sonnet', desc: 'バランス型' },
]

const MODES = [
  { id: 'standard', label: '標準', icon: MessageSquare, desc: 'バランス良い回答' },
  { id: 'strict', label: '厳密', icon: BookOpen, desc: '根拠重視・慎重' },
  { id: 'thinking', label: '思考', icon: Brain, desc: '深い分析・段階的推論' },
]

// 検索スコープ定義 (4 種類 — 社内マニュアル / 人材検索 / 注文検索 / Web 検索)
const SEARCH_SCOPES = [
  {
    id: 'manual',
    label: '社内マニュアル',
    shortLabel: 'マニュアル',
    icon: BookOpen,
    desc: '社内マニュアル・規程だけを検索。他のカテゴリは出りません',
    color: 'bg-blue-600',
    textColor: 'text-blue-400',
  },
  {
    id: 'personnel',
    label: '人材検索',
    shortLabel: '人材',
    icon: Users,
    desc: '社員のスキル・経験・資格のみを検索',
    color: 'bg-amber-600',
    textColor: 'text-amber-400',
  },
  {
    id: 'orders',
    label: '注文検索',
    shortLabel: '注文',
    icon: Package,
    desc: '納品書 (47都道府県分) と製品仕様書を検索。会社名・都道府県・型番で絞り込み',
    color: 'bg-emerald-600',
    textColor: 'text-emerald-400',
  },
  {
    id: 'web',
    label: 'Web 検索',
    shortLabel: 'Web',
    icon: Globe,
    desc: 'インターネット上の最新情報を検索',
    color: 'bg-purple-600',
    textColor: 'text-purple-400',
  },
]

function Sidebar({
  user, conversations, setConversations, activeConversationId,
  onNewChat, onSelectConversation, onDeleteConversation,
  settings, onSettingsChange, isOpen, onToggle, onOpenSettings, userProfile,
}) {
  const navigate = useNavigate()
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [loadingConvs, setLoadingConvs] = useState(false)

  useEffect(() => {
    loadConversations()
  }, [])

  const loadConversations = async () => {
    setLoadingConvs(true)
    try {
      const data = await apiClient.getConversations()
      setConversations(data.conversations || [])
    } catch (e) {
      console.error('Failed to load conversations', e)
    } finally {
      setLoadingConvs(false)
    }
  }

  const handleDeleteConversation = async (e, conversationId) => {
    e.stopPropagation()
    if (!window.confirm('この会話を削除しますか？')) return
    try {
      await apiClient.deleteConversation(conversationId)
      onDeleteConversation(conversationId)
    } catch (err) {
      console.error('Delete failed', err)
    }
  }

  const updateSetting = (key, value) => {
    onSettingsChange(prev => ({ ...prev, [key]: value }))
  }

  return (
    <>
      {/* サイドバー本体 */}
      <aside
        className={`
          flex flex-col bg-surface-950 border-r border-surface-800 transition-all duration-300 overflow-hidden
          ${isOpen ? 'w-72' : 'w-0'}
        `}
      >
        <div className="flex flex-col h-full min-w-72">
          {/* ヘッダー */}
          <div className="flex items-center justify-between p-4 border-b border-surface-800">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-brand-600 rounded-lg flex items-center justify-center">
                <Brain size={16} className="text-white" />
              </div>
              <div>
                <h1 className="text-sm font-bold text-white">社内AIアシスタント</h1>
                <p className="text-xs text-surface-400">Knowledge Hub</p>
              </div>
            </div>
          </div>

          {/* ナビゲーション */}
          <div className="p-2 border-b border-surface-800">
            <button
              onClick={() => { onNewChat(); navigate('/') }}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium transition-colors"
            >
              <Plus size={16} />
              新しいチャット
            </button>
          </div>

          {/* 会話履歴 */}
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            <p className="text-xs text-surface-500 px-2 py-1 font-medium uppercase tracking-wider">
              会話履歴
            </p>
            {loadingConvs ? (
              <div className="flex justify-center py-4">
                <div className="w-5 h-5 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
              </div>
            ) : conversations.length === 0 ? (
              <p className="text-xs text-surface-500 px-2 py-2">まだ会話がありません</p>
            ) : (
              conversations.map(conv => (
                <ConversationItem
                  key={conv.conversationId}
                  conversation={conv}
                  isActive={conv.conversationId === activeConversationId}
                  onSelect={() => { onSelectConversation(conv); navigate('/') }}
                  onDelete={(e) => handleDeleteConversation(e, conv.conversationId)}
                />
              ))
            )}
          </div>

          {/* 設定セクション */}
          <div className="border-t border-surface-800">
            <button
              onClick={() => setSettingsOpen(v => !v)}
              className="w-full flex items-center justify-between px-4 py-3 text-sm text-surface-300 hover:text-white transition-colors"
            >
              <div className="flex items-center gap-2">
                <Sliders size={16} />
                <span>詳細設定</span>
              </div>
              {settingsOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </button>

            {settingsOpen && (
              <div className="px-4 pb-4 space-y-4 border-t border-surface-800 pt-3 overflow-y-auto max-h-72">
                {/* モデル選択 */}
                <SettingSection label="AIモデル" icon={<Brain size={14} />}>
                  <select
                    value={settings.modelId}
                    onChange={e => updateSetting('modelId', e.target.value)}
                    className="w-full bg-surface-800 text-white text-xs rounded-lg px-3 py-2 border border-surface-700 focus:border-brand-500 focus:outline-none"
                  >
                    {MODELS.map(m => (
                      <option key={m.id} value={m.id}>{m.label} - {m.desc}</option>
                    ))}
                  </select>
                </SettingSection>

                {/* 応答モード */}
                <SettingSection label="応答モード" icon={<Settings size={14} />}>
                  <div className="grid grid-cols-3 gap-1">
                    {MODES.map(mode => (
                      <button
                        key={mode.id}
                        onClick={() => updateSetting('mode', mode.id)}
                        title={mode.desc}
                        className={`flex flex-col items-center gap-1 py-2 px-1 rounded-lg text-xs transition-colors ${
                          settings.mode === mode.id
                            ? 'bg-brand-600 text-white'
                            : 'bg-surface-800 text-surface-400 hover:bg-surface-700 hover:text-white'
                        }`}
                      >
                        <mode.icon size={14} />
                        {mode.label}
                      </button>
                    ))}
                  </div>
                </SettingSection>

                {/* 温度 */}
                <SettingSection label={`回答の幅: ${settings.temperature.toFixed(1)}`} icon={<Thermometer size={14} />}>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.1"
                    value={settings.temperature}
                    onChange={e => updateSetting('temperature', parseFloat(e.target.value))}
                    className="w-full accent-brand-500"
                  />
                  <div className="flex justify-between text-xs text-surface-500">
                    <span>正確</span>
                    <span>創造的</span>
                  </div>
                </SettingSection>

                {/* 最大トークン */}
                <SettingSection label={`最大トークン: ${settings.maxTokens}`} icon={<Hash size={14} />}>
                  <input
                    type="range"
                    min="512"
                    max="4096"
                    step="256"
                    value={settings.maxTokens}
                    onChange={e => updateSetting('maxTokens', parseInt(e.target.value))}
                    className="w-full accent-brand-500"
                  />
                  <div className="flex justify-between text-xs text-surface-500">
                    <span>512</span>
                    <span>4096</span>
                  </div>
                </SettingSection>

                {/* テーマ */}
                <SettingSection label="画面テーマ" icon={<Sun size={14} />}>
                  <div className="grid grid-cols-2 gap-1">
                    {[
                      { id: 'dark', label: 'ブラック', icon: Moon },
                      { id: 'light', label: 'ホワイト', icon: Sun },
                    ].map(({ id, label, icon: Icon }) => (
                      <button
                        key={id}
                        onClick={() => updateSetting('theme', id)}
                        className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-lg text-xs transition-colors ${
                          settings.theme === id
                            ? 'bg-brand-600 text-white'
                            : 'bg-surface-800 text-surface-400 hover:bg-surface-700 hover:text-white'
                        }`}
                      >
                        <Icon size={13} />
                        {label}
                      </button>
                    ))}
                  </div>
                </SettingSection>

                {/* 検索スコープ - メインの切り替えUI */}
                <SettingSection label="ナレッジ検索範囲" icon={<Globe size={14} />}>
                  <div className="space-y-1.5">
                    {SEARCH_SCOPES.map(scope => {
                      const isActive = settings.searchScope === scope.id
                      return (
                        <button
                          key={scope.id}
                          onClick={() => updateSetting('searchScope', scope.id)}
                          className={`
                            w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs transition-all
                            ${isActive
                              ? `${scope.color} text-white shadow-lg`
                              : 'bg-surface-800 text-surface-400 hover:bg-surface-700 hover:text-white'
                            }
                          `}
                        >
                          <scope.icon size={15} className="shrink-0" />
                          <div className="text-left min-w-0">
                            <div className="font-semibold leading-tight">{scope.label}</div>
                            {isActive && (
                              <div className="text-[10px] opacity-80 mt-0.5 leading-tight truncate">{scope.desc}</div>
                            )}
                          </div>
                          {isActive && (
                            <div className="ml-auto w-1.5 h-1.5 rounded-full bg-white shrink-0" />
                          )}
                        </button>
                      )
                    })}
                  </div>
                  {/* 現在の検索範囲バッジ */}
                  {(() => {
                    const current = SEARCH_SCOPES.find(s => s.id === settings.searchScope)
                    return current ? (
                      <div className={`mt-2 flex items-center gap-1.5 text-[10px] ${current.textColor}`}>
                        <current.icon size={10} />
                        <span>現在: {current.label}を検索中</span>
                      </div>
                    ) : null
                  })()}
                </SettingSection>
              </div>
            )}
          </div>

          {/* ユーザー情報 + 設定ボタン */}
          <div className="border-t border-surface-800 p-3 flex items-center gap-2">
            <div className="w-8 h-8 bg-brand-700 rounded-full flex items-center justify-center flex-shrink-0">
              <Brain size={16} className="text-white" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs text-white truncate">{userProfile?.name || '社内AIアシスタント'}</p>
              <p className="text-xs text-surface-500 truncate">{userProfile?.role || 'プロフィール未設定'}</p>
            </div>
            <button
              onClick={onOpenSettings}
              className="p-1.5 text-surface-400 hover:text-white hover:bg-surface-800 rounded-lg transition-colors flex-shrink-0"
              title="設定"
            >
              <Settings size={15} />
            </button>
          </div>
        </div>
      </aside>

      {/* トグルボタン */}
      <button
        onClick={onToggle}
        className="flex-shrink-0 self-center w-5 h-10 bg-surface-800 hover:bg-surface-700 border border-surface-700 rounded-r-lg flex items-center justify-center text-surface-400 hover:text-white transition-colors z-10"
      >
        {isOpen ? <ChevronLeft size={12} /> : <ChevronRight size={12} />}
      </button>
    </>
  )
}

function ConversationItem({ conversation, isActive, onSelect, onDelete }) {
  const [hovered, setHovered] = useState(false)

  return (
    <div
      onClick={onSelect}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className={`w-full flex items-start gap-2 px-3 py-2 rounded-lg text-sm transition-colors group cursor-pointer ${
        isActive ? 'bg-surface-700 text-white' : 'text-surface-400 hover:text-white hover:bg-surface-800'
      }`}
    >
      <MessageSquare size={14} className="mt-0.5 flex-shrink-0" />
      <div className="flex-1 min-w-0 text-left">
        <p className="truncate text-xs font-medium">{conversation.title || '新しい会話'}</p>
        <p className="text-xs text-surface-500 mt-0.5">
          {conversation.updatedAt
            ? formatDistanceToNow(new Date(conversation.updatedAt), { addSuffix: true, locale: ja })
            : ''}
        </p>
      </div>
      {hovered && (
        <button
          onClick={onDelete}
          className="p-1 text-surface-500 hover:text-red-400 transition-colors rounded"
        >
          <Trash2 size={12} />
        </button>
      )}
    </div>
  )
}

function SettingSection({ label, icon, children }) {
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5 text-xs text-surface-400 font-medium">
        {icon}
        {label}
      </div>
      {children}
    </div>
  )
}

export default Sidebar
