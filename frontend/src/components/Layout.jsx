import React, { useState, useCallback, useEffect } from 'react'
import { Routes, Route } from 'react-router-dom'
import Sidebar from './Sidebar.jsx'
import ChatArea from './ChatArea.jsx'
import DocumentPanel from './DocumentPanel.jsx'
import SettingsModal from './SettingsModal.jsx'

const DEFAULT_SETTINGS = {
  modelId: 'anthropic.claude-3-5-sonnet-20241022-v2:0',
  mode: 'standard',
  temperature: 0.7,
  maxTokens: 2048,
  searchScope: 'manual',
  language: 'ja',
  streamResponse: true,
  theme: 'dark',
}

const DEFAULT_USER_PROFILE = {
  name: '',
  role: '',
  department: '',
  context: '',
}

const DEFAULT_NOTIFICATION_CONFIG = {
  email: '',
  slackWebhook: '',
  teamsWebhook: '',
}

const STORAGE_KEY_PROFILE = 'ai_agent_user_profile'
const STORAGE_KEY_NOTIFY = 'ai_agent_notification_config'

function loadFromStorage(key, defaultValue) {
  try {
    const stored = localStorage.getItem(key)
    return stored ? { ...defaultValue, ...JSON.parse(stored) } : defaultValue
  } catch {
    return defaultValue
  }
}

function ChatLayout() {
  const [conversations, setConversations] = useState([])
  const [activeConversationId, setActiveConversationId] = useState(null)
  const [activeSessionId, setActiveSessionId] = useState(null)
  const [messages, setMessages] = useState([])
  const [selectedSource, setSelectedSource] = useState(null)
  const [settings, setSettings] = useState(DEFAULT_SETTINGS)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [documentPanelOpen, setDocumentPanelOpen] = useState(false)
  const [settingsModalOpen, setSettingsModalOpen] = useState(false)
  const [userProfile, setUserProfile] = useState(() => loadFromStorage(STORAGE_KEY_PROFILE, DEFAULT_USER_PROFILE))
  const [notificationConfig, setNotificationConfig] = useState(() => loadFromStorage(STORAGE_KEY_NOTIFY, DEFAULT_NOTIFICATION_CONFIG))

  useEffect(() => {
    document.documentElement.classList.toggle('light', settings.theme === 'light')
  }, [settings.theme])

  // userProfile / notificationConfig を localStorage に永続化
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_PROFILE, JSON.stringify(userProfile))
  }, [userProfile])

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_NOTIFY, JSON.stringify(notificationConfig))
  }, [notificationConfig])

  const handleNewChat = useCallback(() => {
    setActiveConversationId(null)
    setActiveSessionId(null)
    setMessages([])
    setSelectedSource(null)
    setDocumentPanelOpen(false)
  }, [])

  // 検索スコープが変わったら強制的に新しいチャットを開始する
  // (異なるスコープの会話履歴が同一セッションに混ざるのを防止)
  const handleSettingsChange = useCallback((nextOrUpdater) => {
    setSettings(prev => {
      const next = typeof nextOrUpdater === 'function' ? nextOrUpdater(prev) : nextOrUpdater
      if (next?.searchScope && next.searchScope !== prev.searchScope) {
        // メッセージが既にある会話のみリセット (ウェルカム画面では無視)
        setActiveConversationId(curId => {
          if (curId) {
            setActiveSessionId(null)
            setMessages([])
            setSelectedSource(null)
            setDocumentPanelOpen(false)
            return null
          }
          return curId
        })
      }
      return next
    })
  }, [])

  const handleSelectConversation = useCallback((conversation) => {
    setActiveConversationId(conversation.conversationId)
    setActiveSessionId(conversation.sessionId)
    setSelectedSource(null)
  }, [])

  const handleMessageSent = useCallback((conversationId, sessionId, conversationTitle) => {
    setActiveConversationId(conversationId)
    setActiveSessionId(sessionId)
    setConversations(prev => {
      const exists = prev.find(c => c.conversationId === conversationId)
      if (exists) {
        return prev.map(c =>
          c.conversationId === conversationId
            ? { ...c, updatedAt: new Date().toISOString() }
            : c
        )
      }
      return [{
        conversationId,
        sessionId,
        title: conversationTitle,
        updatedAt: new Date().toISOString(),
      }, ...prev]
    })
  }, [])

  const handleSourceClick = useCallback((source) => {
    setSelectedSource(source)
    setDocumentPanelOpen(true)
  }, [])

  const handleDeleteConversation = useCallback((conversationId) => {
    setConversations(prev => prev.filter(c => c.conversationId !== conversationId))
    if (activeConversationId === conversationId) handleNewChat()
  }, [activeConversationId, handleNewChat])

  return (
    <div className="flex h-screen bg-surface-900 text-white overflow-hidden">
      <Sidebar
        conversations={conversations}
        setConversations={setConversations}
        activeConversationId={activeConversationId}
        onNewChat={handleNewChat}
        onSelectConversation={handleSelectConversation}
        onDeleteConversation={handleDeleteConversation}
        settings={settings}
        onSettingsChange={handleSettingsChange}
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(v => !v)}
        onOpenSettings={() => setSettingsModalOpen(true)}
        userProfile={userProfile}
      />

      <div className="flex flex-1 min-w-0 overflow-hidden">
        <Routes>
          <Route
            path="/"
            element={
              <ChatArea
                conversationId={activeConversationId}
                sessionId={activeSessionId}
                messages={messages}
                setMessages={setMessages}
                settings={settings}
                userProfile={userProfile}
                notificationConfig={notificationConfig}
                onMessageSent={handleMessageSent}
                onSourceClick={handleSourceClick}
                onToggleDocPanel={() => setDocumentPanelOpen(v => !v)}
                documentPanelOpen={documentPanelOpen}
              />
            }
          />
        </Routes>

        {documentPanelOpen && selectedSource && (
          <DocumentPanel source={selectedSource} onClose={() => setDocumentPanelOpen(false)} />
        )}
      </div>

      <SettingsModal
        isOpen={settingsModalOpen}
        onClose={() => setSettingsModalOpen(false)}
        userProfile={userProfile}
        onUserProfileChange={setUserProfile}
        notificationConfig={notificationConfig}
        onNotificationConfigChange={setNotificationConfig}
      />
    </div>
  )
}

export default ChatLayout
