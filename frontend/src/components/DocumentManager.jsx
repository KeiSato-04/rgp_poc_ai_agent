import React, { useState, useEffect, useRef } from 'react'
import { Upload, Trash2, FileText, RefreshCw, Search, ChevronLeft, Plus, Check, AlertCircle, Loader2 } from 'lucide-react'
import { apiClient } from '../services/api.js'
import { formatDistanceToNow } from 'date-fns'
import { ja } from 'date-fns/locale'

const CATEGORIES = [
  { id: 'manual', label: 'マニュアル', description: '業務手順書・操作マニュアル' },
  { id: 'personnel', label: '人材情報', description: '社員プロフィール・スキルシート' },
  { id: 'general', label: 'その他', description: 'その他の社内資料' },
]

const ALLOWED_TYPES = {
  'application/pdf': '.pdf',
  'text/plain': '.txt',
  'application/msword': '.doc',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
}

function DocumentManager({ user }) {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [deleting, setDeleting] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [uploadStatus, setUploadStatus] = useState(null) // { type: 'success'|'error', message: '' }
  const [uploadCategory, setUploadCategory] = useState('manual')
  const fileInputRef = useRef(null)

  useEffect(() => {
    loadDocuments()
  }, [])

  const loadDocuments = async () => {
    setLoading(true)
    try {
      const data = await apiClient.getDocuments()
      setDocuments(data.documents || [])
    } catch (e) {
      console.error('Failed to load documents', e)
    } finally {
      setLoading(false)
    }
  }

  const handleFileUpload = async (e) => {
    const files = Array.from(e.target.files)
    if (files.length === 0) return

    setUploading(true)
    setUploadStatus(null)

    let successCount = 0
    let errorCount = 0

    for (const file of files) {
      if (!(file.type in ALLOWED_TYPES)) {
        setUploadStatus({ type: 'error', message: `${file.name}: サポートされていないファイル形式です` })
        errorCount++
        continue
      }

      if (file.size > 50 * 1024 * 1024) {
        setUploadStatus({ type: 'error', message: `${file.name}: ファイルサイズが50MBを超えています` })
        errorCount++
        continue
      }

      try {
        const fileContent = await readFileAsBase64(file)
        await apiClient.uploadDocument({
          fileName: file.name,
          fileContent,
          contentType: file.type,
          category: uploadCategory,
        })
        successCount++
      } catch (err) {
        console.error(`Upload failed for ${file.name}:`, err)
        errorCount++
      }
    }

    if (successCount > 0) {
      setUploadStatus({
        type: 'success',
        message: `${successCount}件のファイルをアップロードしました。Knowledge Baseの同期が開始されました。`,
      })
      await loadDocuments()
    }
    if (errorCount > 0 && successCount === 0) {
      setUploadStatus({ type: 'error', message: 'アップロードに失敗しました' })
    }

    setUploading(false)
    e.target.value = ''
    setTimeout(() => setUploadStatus(null), 5000)
  }

  const handleDelete = async (fileName) => {
    if (!window.confirm(`「${fileName}」を削除しますか？`)) return

    setDeleting(fileName)
    try {
      await apiClient.deleteDocument(encodeURIComponent(fileName))
      setDocuments(prev => prev.filter(d => d.fileName !== fileName))
      setUploadStatus({ type: 'success', message: `${fileName} を削除しました` })
      setTimeout(() => setUploadStatus(null), 3000)
    } catch (err) {
      console.error('Delete failed', err)
      setUploadStatus({ type: 'error', message: '削除に失敗しました' })
    } finally {
      setDeleting(null)
    }
  }

  const readFileAsBase64 = (file) => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => {
        const base64 = reader.result.split(',')[1]
        resolve(base64)
      }
      reader.onerror = reject
      reader.readAsDataURL(file)
    })
  }

  const formatFileSize = (bytes) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  }

  const getCategoryFromKey = (key) => {
    if (key.includes('/manual/')) return 'manual'
    if (key.includes('/personnel/')) return 'personnel'
    return 'general'
  }

  const filteredDocs = documents.filter(doc => {
    const matchesSearch = !searchQuery || doc.fileName.toLowerCase().includes(searchQuery.toLowerCase())
    const matchesCategory = selectedCategory === 'all' || getCategoryFromKey(doc.key) === selectedCategory
    return matchesSearch && matchesCategory
  })

  return (
    <div className="flex-1 flex flex-col bg-surface-900 min-h-0">
      {/* ヘッダー */}
      <div className="px-6 py-4 border-b border-surface-800 flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold text-white">ドキュメント管理</h1>
          <p className="text-sm text-surface-400 mt-0.5">
            Knowledge Base に登録する社内資料を管理します
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={loadDocuments}
            className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-surface-400 hover:text-white hover:bg-surface-800 transition-colors"
          >
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
            更新
          </button>
          <label
            className="flex items-center gap-2 px-4 py-2 bg-brand-600 hover:bg-brand-700 rounded-lg text-sm font-medium text-white cursor-pointer transition-colors"
          >
            {uploading ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Upload size={16} />
            )}
            アップロード
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.txt,.doc,.docx"
              onChange={handleFileUpload}
              disabled={uploading}
              className="hidden"
            />
          </label>
        </div>
      </div>

      {/* フィルター & 設定 */}
      <div className="px-6 py-3 border-b border-surface-800 flex items-center gap-4">
        <div className="relative flex-1 max-w-sm">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-surface-500" />
          <input
            type="text"
            placeholder="ファイル名で検索..."
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            className="w-full bg-surface-800 text-white text-sm pl-9 pr-4 py-2 rounded-lg border border-surface-700 focus:border-brand-500 focus:outline-none placeholder-surface-500"
          />
        </div>

        <div className="flex gap-1">
          <button
            onClick={() => setSelectedCategory('all')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              selectedCategory === 'all' ? 'bg-brand-600 text-white' : 'text-surface-400 hover:text-white hover:bg-surface-800'
            }`}
          >
            すべて ({documents.length})
          </button>
          {CATEGORIES.map(cat => {
            const count = documents.filter(d => getCategoryFromKey(d.key) === cat.id).length
            return (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  selectedCategory === cat.id ? 'bg-brand-600 text-white' : 'text-surface-400 hover:text-white hover:bg-surface-800'
                }`}
              >
                {cat.label} ({count})
              </button>
            )
          })}
        </div>

        <div className="flex items-center gap-2">
          <label className="text-xs text-surface-400">アップロード先:</label>
          <select
            value={uploadCategory}
            onChange={e => setUploadCategory(e.target.value)}
            className="bg-surface-800 text-white text-xs rounded-lg px-2 py-1.5 border border-surface-700 focus:border-brand-500 focus:outline-none"
          >
            {CATEGORIES.map(cat => (
              <option key={cat.id} value={cat.id}>{cat.label}</option>
            ))}
          </select>
        </div>
      </div>

      {/* ステータスメッセージ */}
      {uploadStatus && (
        <div className={`mx-6 mt-3 flex items-center gap-2 px-4 py-3 rounded-xl text-sm ${
          uploadStatus.type === 'success'
            ? 'bg-green-900/30 border border-green-700/50 text-green-300'
            : 'bg-red-900/30 border border-red-700/50 text-red-300'
        }`}>
          {uploadStatus.type === 'success' ? <Check size={16} /> : <AlertCircle size={16} />}
          {uploadStatus.message}
        </div>
      )}

      {/* ドキュメント一覧 */}
      <div className="flex-1 overflow-y-auto p-6">
        {loading ? (
          <div className="flex justify-center py-12">
            <Loader2 size={32} className="text-brand-500 animate-spin" />
          </div>
        ) : filteredDocs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-surface-500">
            <FileText size={48} className="mb-4 opacity-50" />
            <p className="text-lg font-medium mb-2">
              {searchQuery ? '検索結果がありません' : 'ドキュメントがありません'}
            </p>
            <p className="text-sm">
              {searchQuery ? '別のキーワードで検索してください' : '「アップロード」ボタンからPDFを追加してください'}
            </p>
          </div>
        ) : (
          <div className="grid gap-3">
            {filteredDocs.map(doc => (
              <DocumentRow
                key={doc.key}
                doc={doc}
                category={getCategoryFromKey(doc.key)}
                onDelete={handleDelete}
                isDeleting={deleting === doc.fileName}
                formatFileSize={formatFileSize}
              />
            ))}
          </div>
        )}
      </div>

      {/* ドラッグ&ドロップ説明 */}
      <div className="px-6 py-3 border-t border-surface-800">
        <p className="text-xs text-surface-600 text-center">
          対応形式: PDF, TXT, DOC, DOCX (最大50MB) • アップロード後、自動的にKnowledge Baseが更新されます
        </p>
      </div>
    </div>
  )
}

function DocumentRow({ doc, category, onDelete, isDeleting, formatFileSize }) {
  const categoryLabel = { manual: 'マニュアル', personnel: '人材情報', general: 'その他' }[category] || 'その他'
  const categoryColor = {
    manual: 'text-blue-400 bg-blue-900/30',
    personnel: 'text-orange-400 bg-orange-900/30',
    general: 'text-surface-400 bg-surface-800',
  }[category]

  return (
    <div className="flex items-center gap-4 p-4 bg-surface-800/50 border border-surface-700/50 rounded-xl hover:border-surface-600 transition-colors group">
      <div className="w-10 h-10 bg-brand-700/30 rounded-xl flex items-center justify-center flex-shrink-0">
        <FileText size={20} className="text-brand-400" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <p className="text-sm font-medium text-white truncate">{doc.fileName}</p>
          <span className={`px-2 py-0.5 rounded-full text-xs font-medium flex-shrink-0 ${categoryColor}`}>
            {categoryLabel}
          </span>
        </div>
        <div className="flex items-center gap-3 text-xs text-surface-500">
          <span>{formatFileSize(doc.size)}</span>
          <span>•</span>
          <span>
            {doc.lastModified
              ? formatDistanceToNow(new Date(doc.lastModified), { addSuffix: true, locale: ja })
              : '不明'}
          </span>
        </div>
      </div>
      <button
        onClick={() => onDelete(doc.fileName)}
        disabled={isDeleting}
        className="p-2 rounded-lg text-surface-500 hover:text-red-400 hover:bg-red-900/20 transition-colors opacity-0 group-hover:opacity-100"
      >
        {isDeleting ? (
          <Loader2 size={16} className="animate-spin" />
        ) : (
          <Trash2 size={16} />
        )}
      </button>
    </div>
  )
}

export default DocumentManager
