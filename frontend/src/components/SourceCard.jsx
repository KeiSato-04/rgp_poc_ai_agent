import React, { useState } from 'react'
import { FileText, Download, Loader2 } from 'lucide-react'
import { apiClient } from '../services/api.js'

/**
 * KB が返すファイル名/キーをユーザー表示用の PDF 名/キーに変換する。
 * 例: DeliveryNote/delivery_10.json → DeliveryNote/delivery_10.pdf
 *      manuals/foo.pdf                → manuals/foo.pdf (そのまま)
 */
function toDisplay(source) {
  const rawKey = (source.uri || '').replace(/^s3:\/\/[^/]+\//, '')
  const rawName = source.fileName || rawKey.split('/').pop() || '不明なファイル'
  const pdfKey = rawKey.endsWith('.json') ? rawKey.replace(/\.json$/, '.pdf') : rawKey
  const pdfName = rawName.endsWith('.json') ? rawName.replace(/\.json$/, '.pdf') : rawName
  return { pdfKey, pdfName }
}

function SourceCard({ source, index, onClick }) {
  const { pdfKey, pdfName } = toDisplay(source)
  const pageInfo = source.pageNumber ? `p.${source.pageNumber}` : ''
  const score = source.score ? Math.round(source.score * 100) : null
  const [opening, setOpening] = useState(false)

  const handleOpenPdf = async (e) => {
    e.stopPropagation()
    if (!pdfKey || opening) return
    try {
      setOpening(true)
      const { url, fileName } = await apiClient.getDocumentUrl(pdfKey)
      // presigned URL に ResponseContentDisposition=attachment を付けているので
      // クリックでそのまま DL される (PDF/PPTX どちらも)
      const a = document.createElement('a')
      a.href = url
      a.rel = 'noopener'
      if (fileName) a.download = fileName
      document.body.appendChild(a)
      a.click()
      a.remove()
    } catch (err) {
      console.error('presigned URL 取得失敗', err)
      alert('ファイルをダウンロードできませんでした: ' + err.message)
    } finally {
      setOpening(false)
    }
  }

  return (
    <div
      onClick={onClick}
      className="flex items-center gap-2 px-3 py-2 bg-surface-700/60 hover:bg-surface-700 border border-surface-600/50 hover:border-brand-500/50 rounded-xl text-xs transition-all group max-w-xs cursor-pointer"
    >
      <div className="w-6 h-6 bg-brand-600/30 rounded-lg flex items-center justify-center flex-shrink-0 group-hover:bg-brand-600/50 transition-colors">
        <FileText size={12} className="text-brand-400" />
      </div>
      <div className="flex-1 min-w-0 text-left">
        <p className="text-surface-200 font-medium truncate">
          📄 {pdfName}
          {pageInfo && <span className="text-surface-400 ml-1">{pageInfo}</span>}
        </p>
        {score !== null && (
          <p className="text-surface-500 text-xs">
            関連度: {score}%
          </p>
        )}
      </div>
      <button
        onClick={handleOpenPdf}
        title="ファイルをダウンロード"
        className="p-1 rounded-md text-surface-500 hover:text-brand-400 hover:bg-surface-600 transition-colors flex-shrink-0"
      >
        {opening ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />}
      </button>
    </div>
  )
}

export default SourceCard
