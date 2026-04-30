import React, { useState, useRef, useEffect, useCallback } from 'react'
import { Send, PanelRight, PanelRightClose, Loader2, Share2, Mail, MessageSquare, Users2, ChevronRight, X } from 'lucide-react'
import MessageBubble from './MessageBubble.jsx'
import WelcomeScreen from './WelcomeScreen.jsx'
import { apiClient } from '../services/api.js'

function ChatArea({
  conversationId, sessionId, messages, setMessages,
  settings, userProfile, notificationConfig,
  onMessageSent, onSourceClick, onToggleDocPanel, documentPanelOpen,
}) {
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState(null)
  const [suggestions, setSuggestions] = useState([])
  const [shareTarget, setShareTarget] = useState(null) // {content, index}
  const [editingIndex, setEditingIndex] = useState(null)
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)
  const currentConversationId = useRef(conversationId)
  const currentSessionId = useRef(sessionId)
  // 送信後に自分で setActive… したるープで loadMessages が走らないようガード
  const skipNextLoadRef = useRef(false)

  useEffect(() => {
    currentConversationId.current = conversationId
    currentSessionId.current = sessionId
  }, [conversationId, sessionId])

  useEffect(() => {
    if (skipNextLoadRef.current) {
      skipNextLoadRef.current = false
      return
    }
    if (conversationId) {
      // 切替前の旧メッセージをすぐにクリア (再描画ガタつき・重複表示防止)
      setMessages([])
      setSuggestions([])
      loadMessages(conversationId)
    } else {
      setMessages([])
      setSuggestions([])
    }
  }, [conversationId])

  const loadMessages = async (convId) => {
    try {
      const data = await apiClient.getMessages(convId)
      // backend は timestamp 昇順を返すが、念のためフロントでも昇順ソート
      const sorted = [...(data.messages || [])].sort((a, b) =>
        (a.timestamp || '').localeCompare(b.timestamp || '')
      )
      setMessages(sorted)
    } catch (e) {
      console.error('Failed to load messages', e)
    }
  }

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, suggestions])

  const handleSend = useCallback(async (messageText = null, options = {}) => {
    const text = (messageText || input).trim()
    if (!text || isLoading) return

    setInput('')
    setError(null)
    setIsLoading(true)
    setSuggestions([])
    setEditingIndex(null)

    const userMessage = {
      messageId: `temp-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    }
    if (options.truncateBeforeIndex !== undefined) {
      // 編集再送信: そのメッセージ以降を捨てて追加
      setMessages(prev => [...prev.slice(0, options.truncateBeforeIndex), userMessage])
    } else {
      setMessages(prev => [...prev, userMessage])
    }

    try {
      const response = await apiClient.sendMessage({
        message: text,
        sessionId: currentSessionId.current,
        conversationId: currentConversationId.current,
        title: text.slice(0, 50),
        settings,
        userProfile,
      })

      const assistantMessage = {
        messageId: `temp-${Date.now()}-ai`,
        role: 'assistant',
        content: response.response,
        timestamp: response.timestamp,
        citations: response.sources || [],
      }
      setMessages(prev => [...prev, assistantMessage])

      if (response.suggestions?.length > 0) {
        setSuggestions(response.suggestions)
      }

      // 今の送信で conversationId が変わる可能性があるため、次の useEffect で loadMessages をスキップ
      skipNextLoadRef.current = true
      onMessageSent(response.conversationId, response.sessionId, text.slice(0, 50))
    } catch (err) {
      console.error('Send message error', err)
      setError(err.message || 'メッセージの送信に失敗しました')
      setMessages(prev => prev.filter(m => m.messageId !== userMessage.messageId))
    } finally {
      setIsLoading(false)
      inputRef.current?.focus()
    }
  }, [input, isLoading, settings, userProfile, onMessageSent, setMessages])

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const modeLabel = {
    standard: '標準モード',
    strict: '厳密モード',
    thinking: '思考モード',
  }[settings.mode] || '標準モード'

  const scopeLabel = {
    manual: '社内マニュアル',
    personnel: '人材検索',
    orders: '注文検索',
    web: 'Web 検索',
  }[settings.searchScope] || '社内マニュアル'

  return (
    <div className="flex flex-col flex-1 min-w-0 h-full">
      {/* ヘッダー */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-surface-800 bg-surface-900">
        <div>
          <h2 className="text-sm font-semibold text-white">
            {conversationId ? messages[0]?.content?.slice(0, 30) || 'チャット' : '新しいチャット'}
          </h2>
          <div className="flex items-center gap-2 mt-0.5">
            <span className="text-xs text-surface-500">{modeLabel}</span>
            <span className="text-xs text-surface-700">•</span>
            <span className="text-xs text-surface-500">{scopeLabel}</span>
            {userProfile?.name && (
              <>
                <span className="text-xs text-surface-700">•</span>
                <span className="text-xs text-surface-500">{userProfile.name}</span>
              </>
            )}
          </div>
        </div>
        <button
          onClick={onToggleDocPanel}
          className={`p-2 rounded-lg transition-colors ${
            documentPanelOpen
              ? 'bg-brand-600 text-white'
              : 'text-surface-400 hover:text-white hover:bg-surface-800'
          }`}
          title="ドキュメントパネル"
        >
          {documentPanelOpen ? <PanelRightClose size={18} /> : <PanelRight size={18} />}
        </button>
      </div>

      {/* メッセージエリア */}
      <div className="flex-1 overflow-y-auto px-4 py-6 space-y-6">
        {messages.length === 0 ? (
          <WelcomeScreen onQuickAction={handleSend} searchScope={settings?.searchScope} />
        ) : (
          messages.map((msg, idx) => (
            <div key={msg.messageId} className="group relative">
              <MessageBubble
                message={msg}
                onSourceClick={onSourceClick}
                onEdit={msg.role === 'user' ? () => setEditingIndex(idx) : undefined}
                isEditing={editingIndex === idx}
                onCancelEdit={() => setEditingIndex(null)}
                onResend={(newText) => handleSend(newText, { truncateBeforeIndex: idx })}
              />
              {/* 最後のアシスタントメッセージにシェアボタン */}
              {msg.role === 'assistant' && (
                <ShareButton
                  content={msg.content}
                  notificationConfig={notificationConfig}
                />
              )}
            </div>
          ))
        )}

        {/* ローディング */}
        {isLoading && (
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-full bg-brand-600 flex items-center justify-center flex-shrink-0">
              <Loader2 size={16} className="text-white animate-spin" />
            </div>
            <div className="bg-surface-800 rounded-2xl rounded-tl-sm px-4 py-3">
              <div className="flex gap-1.5 items-center h-5">
                {[0, 1, 2].map(i => (
                  <div key={i} className="w-2 h-2 bg-brand-400 rounded-full animate-pulse-dot" style={{ animationDelay: `${i * 0.2}s` }} />
                ))}
              </div>
            </div>
          </div>
        )}

        {/* エラー */}
        {error && (
          <div className="mx-auto max-w-2xl bg-red-900/30 border border-red-700/50 rounded-xl px-4 py-3 text-sm text-red-300">
            ⚠️ {error}
          </div>
        )}

        {/* 質問候補 */}
        {!isLoading && suggestions.length > 0 && (
          <SuggestedQuestions suggestions={suggestions} onSelect={handleSend} onDismiss={() => setSuggestions([])} />
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* 入力エリア */}
      <div className="px-4 py-4 border-t border-surface-800 bg-surface-900">
        <div className="max-w-4xl mx-auto">
          <div className="flex items-end gap-3 bg-surface-800 border border-surface-700 rounded-2xl px-4 py-3 focus-within:border-brand-500 transition-colors">
            <textarea
              ref={inputRef}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="社内マニュアルや人材情報について質問してください... (Shift+Enter で改行)"
              rows={1}
              className="flex-1 bg-transparent text-white text-sm placeholder-surface-500 resize-none outline-none leading-6 max-h-40 overflow-y-auto"
              style={{ height: 'auto', minHeight: '24px' }}
              onInput={e => {
                e.target.style.height = 'auto'
                e.target.style.height = Math.min(e.target.scrollHeight, 160) + 'px'
              }}
              disabled={isLoading}
            />
            <div className="flex items-center gap-2 flex-shrink-0">
              {input.length > 0 && <div className="text-xs text-surface-600 font-mono">{input.length}</div>}
              <button
                onClick={() => handleSend()}
                disabled={!input.trim() || isLoading}
                className={`w-9 h-9 rounded-xl flex items-center justify-center transition-all ${
                  input.trim() && !isLoading
                    ? 'bg-brand-600 hover:bg-brand-700 text-white shadow-lg shadow-brand-900/50'
                    : 'bg-surface-700 text-surface-500 cursor-not-allowed'
                }`}
              >
                {isLoading ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
              </button>
            </div>
          </div>
          <p className="text-xs text-surface-600 text-center mt-2">
            AIは間違いを犯す場合があります。重要な情報は原典を確認してください。
          </p>
        </div>
      </div>

      {/* シェアモーダル */}
      {shareTarget && (
        <ShareModal
          content={shareTarget}
          notificationConfig={notificationConfig}
          onClose={() => setShareTarget(null)}
        />
      )}
    </div>
  )
}

/* ============================================================
   質問候補コンポーネント
   ============================================================ */
function SuggestedQuestions({ suggestions, onSelect, onDismiss }) {
  return (
    <div className="max-w-3xl mx-auto">
      <div className="flex items-center justify-between mb-2">
        <p className="text-xs text-surface-400 font-medium">次の質問候補</p>
        <button onClick={onDismiss} className="text-surface-600 hover:text-surface-400 transition-colors">
          <X size={13} />
        </button>
      </div>
      <div className="flex flex-col gap-2">
        {suggestions.map((q, i) => (
          <button
            key={i}
            onClick={() => { onSelect(q); onDismiss() }}
            className="flex items-center gap-3 text-left px-4 py-2.5 bg-surface-800/60 hover:bg-surface-700 border border-surface-700 hover:border-brand-500 rounded-xl text-sm text-surface-300 hover:text-white transition-all group"
          >
            <ChevronRight size={14} className="text-brand-400 flex-shrink-0 group-hover:translate-x-0.5 transition-transform" />
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}

/* ============================================================
   シェアボタン (メッセージにホバーで表示)
   ============================================================ */
function ShareButton({ content, notificationConfig }) {
  const [open, setOpen] = useState(false)
  const [sending, setSending] = useState(null)
  const [result, setResult] = useState(null)

  const hasEmail = !!notificationConfig?.email
  const hasSlack = !!notificationConfig?.slackWebhook
  const hasTeams = !!notificationConfig?.teamsWebhook
  const hasAny = hasEmail || hasSlack || hasTeams

  if (!hasAny) return null

  const send = async (type) => {
    setSending(type)
    setResult(null)
    try {
      await apiClient.notify({
        type,
        content,
        subject: 'AIアシスタントの回答を共有',
        config: notificationConfig,
      })
      setResult({ type, success: true })
    } catch (e) {
      setResult({ type, success: false, error: e.message })
    } finally {
      setSending(null)
      setTimeout(() => setResult(null), 3000)
    }
  }

  return (
    <div className="mt-1 flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity pl-11">
      {result && (
        <span className={`text-xs px-2 py-0.5 rounded ${result.success ? 'text-green-400' : 'text-red-400'}`}>
          {result.success ? '送信しました ✓' : `失敗: ${result.error}`}
        </span>
      )}
      <span className="text-xs text-surface-500 mr-1">共有:</span>
      {hasEmail && (
        <ActionBtn icon={Mail} label="メール" loading={sending === 'email'} onClick={() => send('email')} />
      )}
      {hasSlack && (
        <ActionBtn icon={MessageSquare} label="Slack" loading={sending === 'slack'} onClick={() => send('slack')} />
      )}
      {hasTeams && (
        <ActionBtn icon={Users2} label="Teams" loading={sending === 'teams'} onClick={() => send('teams')} />
      )}
    </div>
  )
}

function ActionBtn({ icon: Icon, label, loading, onClick }) {
  return (
    <button
      onClick={onClick}
      disabled={loading}
      title={label}
      className="flex items-center gap-1 px-2 py-1 text-xs text-surface-400 hover:text-white bg-surface-800 hover:bg-surface-700 rounded-lg transition-colors disabled:opacity-50"
    >
      {loading ? <Loader2 size={11} className="animate-spin" /> : <Icon size={11} />}
      {label}
    </button>
  )
}

export default ChatArea
