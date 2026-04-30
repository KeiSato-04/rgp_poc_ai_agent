import React from 'react'
import { X, FileText, ExternalLink, Copy, CheckCircle, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { apiClient } from '../services/api.js'

function DocumentPanel({ source, onClose }) {
  const [copied, setCopied] = useState(false)
  const [opening, setOpening] = useState(false)

  const rawKey = (source.uri || '').replace(/^s3:\/\/[^/]+\//, '')
  const rawName = source.fileName || rawKey.split('/').pop() || '不明なファイル'
  // KB は JSON を返すがユーザーには同名 PDF を見せる
  const pdfKey = rawKey.endsWith('.json') ? rawKey.replace(/\.json$/, '.pdf') : rawKey
  const pdfName = rawName.endsWith('.json') ? rawName.replace(/\.json$/, '.pdf') : rawName
  const fileName = pdfName
  const pageInfo = source.pageNumber ? `p.${source.pageNumber}` : ''
  const score = source.score ? Math.round(source.score * 100) : null

  const handleCopyContent = () => {
    navigator.clipboard.writeText(source.content || '')
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const handleOpenPdf = async () => {
    if (!pdfKey || opening) return
    try {
      setOpening(true)
      const { url } = await apiClient.getDocumentUrl(pdfKey)
      window.open(url, '_blank', 'noopener')
    } catch (err) {
      console.error('presigned URL 取得失敗', err)
      alert('PDF を開けませんでした: ' + err.message)
    } finally {
      setOpening(false)
    }
  }

  const s3Uri = source.uri || ''
  const s3Parts = s3Uri.replace('s3://', '').split('/')
  const bucketName = s3Parts[0] || ''
  const objectKey = pdfKey

  return (
    <aside className="w-80 xl:w-96 flex-shrink-0 flex flex-col bg-surface-950 border-l border-surface-800 animate-slide-in">
      {/* ヘッダー */}
      <div className="flex items-center justify-between p-4 border-b border-surface-800">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-8 h-8 bg-brand-700/40 rounded-lg flex items-center justify-center flex-shrink-0">
            <FileText size={16} className="text-brand-400" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-medium text-white truncate">{fileName}</p>
            {pageInfo && (
              <p className="text-xs text-surface-400">{pageInfo}</p>
            )}
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg text-surface-400 hover:text-white hover:bg-surface-800 transition-colors flex-shrink-0"
        >
          <X size={16} />
        </button>
      </div>

      {/* PDF を開くボタン */}
      <div className="px-4 pt-4">
        <button
          onClick={handleOpenPdf}
          disabled={opening}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-brand-600 hover:bg-brand-500 disabled:opacity-60 text-white rounded-xl text-sm font-medium transition-colors"
        >
          {opening ? <Loader2 size={14} className="animate-spin" /> : <ExternalLink size={14} />}
          PDF を新タブで開く
        </button>
      </div>

      {/* メタデータ */}
      <div className="p-4 border-b border-surface-800 space-y-2">
        <MetaRow label="ファイル名" value={fileName} />
        {pageInfo && <MetaRow label="ページ" value={pageInfo} />}
        {score !== null && (
          <div className="flex items-center justify-between">
            <span className="text-xs text-surface-500">関連度スコア</span>
            <div className="flex items-center gap-2">
              <div className="w-20 h-1.5 bg-surface-700 rounded-full overflow-hidden">
                <div
                  className="h-full bg-brand-500 rounded-full"
                  style={{ width: `${score}%` }}
                />
              </div>
              <span className="text-xs text-brand-400 font-mono">{score}%</span>
            </div>
          </div>
        )}
        {bucketName && (
          <MetaRow label="S3バケット" value={bucketName} mono />
        )}
        {objectKey && (
          <MetaRow label="オブジェクトKey" value={objectKey} mono truncate />
        )}
      </div>

      {/* 抽出コンテンツ */}
      <div className="flex-1 overflow-y-auto p-4">
        <div className="flex items-center justify-between mb-2">
          <p className="text-xs font-medium text-surface-400 uppercase tracking-wider">
            引用箇所
          </p>
          <button
            onClick={handleCopyContent}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs text-surface-400 hover:text-white hover:bg-surface-800 transition-colors"
          >
            {copied ? (
              <>
                <CheckCircle size={12} className="text-green-400" />
                <span className="text-green-400">コピー済み</span>
              </>
            ) : (
              <>
                <Copy size={12} />
                コピー
              </>
            )}
          </button>
        </div>

        {source.content ? (
          <div className="bg-surface-800 rounded-xl p-4 text-sm text-surface-200 leading-relaxed whitespace-pre-wrap border border-surface-700">
            {/* ハイライト表示 (実際はキーワードハイライトを追加可能) */}
            {source.content}
          </div>
        ) : (
          <div className="bg-surface-800 rounded-xl p-4 text-sm text-surface-500 text-center">
            コンテンツプレビューは利用できません
          </div>
        )}
      </div>

      {/* フッター */}
      <div className="p-4 border-t border-surface-800">
        <p className="text-xs text-surface-500 text-center">
          Knowledge Base から自動引用されました
        </p>
      </div>
    </aside>
  )
}

function MetaRow({ label, value, mono = false, truncate = false }) {
  return (
    <div className="flex items-start justify-between gap-2">
      <span className="text-xs text-surface-500 flex-shrink-0">{label}</span>
      <span className={`text-xs text-surface-300 text-right ${mono ? 'font-mono' : ''} ${truncate ? 'truncate max-w-44' : ''}`}>
        {value}
      </span>
    </div>
  )
}

export default DocumentPanel
