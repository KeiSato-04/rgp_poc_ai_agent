import React, { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { User, Bot, Pencil, Send, X } from 'lucide-react'
import SourceCard from './SourceCard.jsx'
import { format } from 'date-fns'
import { ja } from 'date-fns/locale'

function MessageBubble({ message, onSourceClick, onEdit, isEditing, onCancelEdit, onResend }) {
  const isUser = message.role === 'user'
  const timestamp = message.timestamp
    ? format(new Date(message.timestamp), 'HH:mm', { locale: ja })
    : ''
  const [editText, setEditText] = useState(message.content)
  const editRef = useRef(null)

  useEffect(() => {
    if (isEditing) {
      setEditText(message.content)
      setTimeout(() => editRef.current?.focus(), 0)
    }
  }, [isEditing, message.content])

  const handleResend = () => {
    const t = editText.trim()
    if (!t) return
    onResend?.(t)
  }

  return (
    <div className={`flex items-start gap-3 animate-fade-in ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* アバター */}
      <div className={`w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 ${
        isUser ? 'bg-surface-600' : 'bg-brand-600'
      }`}>
        {isUser ? <User size={16} className="text-white" /> : <Bot size={16} className="text-white" />}
      </div>

      {/* メッセージ本体 */}
      <div className={`flex flex-col max-w-2xl ${isUser ? 'items-end' : 'items-start'}`}>
        <div className={`
          rounded-2xl px-4 py-3 text-sm leading-relaxed
          ${isUser
            ? 'bg-brand-600 text-white rounded-tr-sm'
            : 'bg-surface-800 text-surface-100 rounded-tl-sm'
          }
        `}>
          {isUser ? (
            isEditing ? (
              <div className="flex flex-col gap-2 min-w-[260px]">
                <textarea
                  ref={editRef}
                  value={editText}
                  onChange={e => setEditText(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      handleResend()
                    }
                    if (e.key === 'Escape') onCancelEdit?.()
                  }}
                  rows={Math.min(Math.max(editText.split('\n').length, 2), 8)}
                  className="bg-brand-700/60 text-white rounded-lg p-2 outline-none resize-none border border-brand-400/40 focus:border-brand-300 text-sm"
                />
                <div className="flex justify-end gap-2">
                  <button
                    onClick={onCancelEdit}
                    className="px-2 py-1 rounded-md text-xs text-white/80 hover:bg-brand-700/80 flex items-center gap-1"
                  >
                    <X size={12} /> キャンセル
                  </button>
                  <button
                    onClick={handleResend}
                    disabled={!editText.trim()}
                    className="px-3 py-1 rounded-md text-xs bg-white text-brand-700 font-medium hover:bg-brand-50 disabled:opacity-50 flex items-center gap-1"
                  >
                    <Send size={12} /> 再送信
                  </button>
                </div>
              </div>
            ) : (
              <p className="whitespace-pre-wrap">{message.content}</p>
            )
          ) : (
            <div className="prose prose-invert prose-sm max-w-none">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  // コードブロック
                  code({ node, inline, className, children, ...props }) {
                    return inline ? (
                      <code
                        className="bg-surface-700 text-brand-300 px-1.5 py-0.5 rounded text-xs font-mono"
                        {...props}
                      >
                        {children}
                      </code>
                    ) : (
                      <pre className="bg-surface-900 rounded-lg p-3 overflow-x-auto text-xs">
                        <code className="text-surface-200 font-mono">{children}</code>
                      </pre>
                    )
                  },
                  // テーブル
                  table({ children }) {
                    return (
                      <div className="overflow-x-auto my-2">
                        <table className="w-full text-xs border-collapse">{children}</table>
                      </div>
                    )
                  },
                  th({ children }) {
                    return (
                      <th className="border border-surface-600 px-3 py-1.5 bg-surface-700 text-left font-medium">
                        {children}
                      </th>
                    )
                  },
                  td({ children }) {
                    return (
                      <td className="border border-surface-700 px-3 py-1.5">{children}</td>
                    )
                  },
                  // リスト
                  ul({ children }) {
                    return <ul className="list-disc list-inside space-y-1 my-2">{children}</ul>
                  },
                  ol({ children }) {
                    return <ol className="list-decimal list-inside space-y-1 my-2">{children}</ol>
                  },
                  // 見出し
                  h1({ children }) {
                    return <h1 className="text-base font-bold text-white mt-4 mb-2">{children}</h1>
                  },
                  h2({ children }) {
                    return <h2 className="text-sm font-semibold text-white mt-3 mb-1.5">{children}</h2>
                  },
                  h3({ children }) {
                    return <h3 className="text-sm font-medium text-surface-200 mt-2 mb-1">{children}</h3>
                  },
                  // 強調
                  strong({ children }) {
                    return <strong className="font-semibold text-white">{children}</strong>
                  },
                  // 引用
                  blockquote({ children }) {
                    return (
                      <blockquote className="border-l-2 border-brand-500 pl-3 text-surface-300 italic my-2">
                        {children}
                      </blockquote>
                    )
                  },
                  // リンク
                  a({ href, children }) {
                    return (
                      <a
                        href={href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-brand-400 hover:text-brand-300 underline"
                      >
                        {children}
                      </a>
                    )
                  },
                }}
              >
                {message.content}
              </ReactMarkdown>
            </div>
          )}
        </div>

        {/* タイムスタンプと編集ボタン */}
        {timestamp && (
          <div className={`flex items-center gap-2 mt-1 px-1 ${isUser ? 'flex-row-reverse' : ''}`}>
            <span className="text-xs text-surface-600">{timestamp}</span>
            {isUser && onEdit && !isEditing && (
              <button
                onClick={onEdit}
                title="この質問を編集して再送信"
                className="opacity-0 group-hover:opacity-100 transition-opacity text-surface-500 hover:text-brand-400"
              >
                <Pencil size={12} />
              </button>
            )}
          </div>
        )}

        {/* 引用ソースカード */}
        {!isUser && message.citations && message.citations.length > 0 && (
          <div className="mt-3 space-y-2 w-full max-w-2xl">
            <p className="text-xs text-surface-500 px-1">参照ドキュメント:</p>
            <div className="flex flex-wrap gap-2">
              {message.citations.map((source, idx) => (
                <SourceCard
                  key={idx}
                  source={source}
                  index={idx + 1}
                  onClick={() => onSourceClick(source)}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

export default MessageBubble
