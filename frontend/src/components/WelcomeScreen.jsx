import React from 'react'
import { Brain, Calendar, DollarSign, Plane, Users, HelpCircle, BookOpen, Globe, Package, MapPin, Building2, Award, Briefcase } from 'lucide-react'

// 検索スコープ別クイックアクション (4 種類)
const QUICK_ACTIONS_BY_SCOPE = {
  manual: [
    {
      id: 'leave',
      icon: Calendar,
      label: '有給休暇の申請',
      description: '取得方法・手順を確認',
      query: '有給休暇の申請方法を教えてください',
      color: 'from-blue-600/20 to-blue-700/10 border-blue-700/30 hover:border-blue-500/50',
      iconColor: 'text-blue-400',
    },
    {
      id: 'expense',
      icon: DollarSign,
      label: '経費精算の方法',
      description: '精算書の書き方・提出先',
      query: '経費精算の手順と申請書の書き方を教えてください',
      color: 'from-green-600/20 to-green-700/10 border-green-700/30 hover:border-green-500/50',
      iconColor: 'text-green-400',
    },
    {
      id: 'rules',
      icon: BookOpen,
      label: '就業規則',
      description: '社内規程・ルールを確認',
      query: '就業規則について教えてください',
      color: 'from-red-600/20 to-red-700/10 border-red-700/30 hover:border-red-500/50',
      iconColor: 'text-red-400',
    },
    {
      id: 'travel',
      icon: Plane,
      label: '出張申請',
      description: '出張・交通費規程',
      query: '出張申請の手続きと規程を教えてください',
      color: 'from-orange-600/20 to-orange-700/10 border-orange-700/30 hover:border-orange-500/50',
      iconColor: 'text-orange-400',
    },
  ],
  personnel: [
    {
      id: 'skill-search',
      icon: Award,
      label: 'スキルで検索',
      description: '特定スキルを持つ社員',
      query: 'AWS と Terraform のスキルを持つ社員を教えてください',
      color: 'from-amber-600/20 to-amber-700/10 border-amber-700/30 hover:border-amber-500/50',
      iconColor: 'text-amber-400',
    },
    {
      id: 'experience',
      icon: Briefcase,
      label: '経験で検索',
      description: 'プロジェクト経験や業務経験',
      query: 'AI ・ 生成AI 関連のプロジェクト経験がある社員を教えてください',
      color: 'from-emerald-600/20 to-emerald-700/10 border-emerald-700/30 hover:border-emerald-500/50',
      iconColor: 'text-emerald-400',
    },
    {
      id: 'cert',
      icon: Users,
      label: '資格で検索',
      description: '保持資格から社員を検索',
      query: 'AWS Solutions Architect 資格を持つ社員を教えてください',
      color: 'from-blue-600/20 to-blue-700/10 border-blue-700/30 hover:border-blue-500/50',
      iconColor: 'text-blue-400',
    },
    {
      id: 'name-search',
      icon: HelpCircle,
      label: '社員名で検索',
      description: '名前からプロファイルを参照',
      query: '佐藤慧 のプロファイルを教えてください',
      color: 'from-purple-600/20 to-purple-700/10 border-purple-700/30 hover:border-purple-500/50',
      iconColor: 'text-purple-400',
    },
  ],
  web: [
    {
      id: 'web-news',
      icon: Globe,
      label: '最新ニュース',
      description: 'インターネットで最新情報を検索',
      query: '最新の生成 AI 業界の動向を教えてください',
      color: 'from-purple-600/20 to-purple-700/10 border-purple-700/30 hover:border-purple-500/50',
      iconColor: 'text-purple-400',
    },
    {
      id: 'web-tech',
      icon: HelpCircle,
      label: '技術トピック調査',
      description: '一般的な技術情報を Web 検索',
      query: 'Bedrock Agents の最新の機能を調べてください',
      color: 'from-blue-600/20 to-blue-700/10 border-blue-700/30 hover:border-blue-500/50',
      iconColor: 'text-blue-400',
    },
    {
      id: 'web-trip',
      icon: Plane,
      label: '旅行・交通情報',
      description: '出張先などを Web から検索',
      query: '東京から大阪までの新幹線料金と所要時間を調べてください',
      color: 'from-orange-600/20 to-orange-700/10 border-orange-700/30 hover:border-orange-500/50',
      iconColor: 'text-orange-400',
    },
    {
      id: 'web-general',
      icon: Brain,
      label: '一般質問',
      description: 'インターネットから幅広く検索',
      query: '今週末の東京の天気を教えてください',
      color: 'from-surface-600/40 to-surface-700/20 border-surface-600/30 hover:border-surface-500/50',
      iconColor: 'text-surface-400',
    },
  ],
  orders: [
    {
      id: 'orders-by-pref',
      icon: MapPin,
      label: '都道府県から検索',
      description: '指定都道府県への納品履歴',
      query: '宮城県に納品した商品と型番を教えてください',
      color: 'from-emerald-600/20 to-emerald-700/10 border-emerald-700/30 hover:border-emerald-500/50',
      iconColor: 'text-emerald-400',
    },
    {
      id: 'orders-by-company',
      icon: Building2,
      label: '会社名から検索',
      description: '取引先別の納品内容',
      query: '東京都の会社にどんな商品を納品したか教えてください',
      color: 'from-blue-600/20 to-blue-700/10 border-blue-700/30 hover:border-blue-500/50',
      iconColor: 'text-blue-400',
    },
    {
      id: 'orders-spec',
      icon: Package,
      label: '商品仕様確認',
      description: '型番から仕様書を参照',
      query: '型番 A-100 の仕様を教えてください',
      color: 'from-orange-600/20 to-orange-700/10 border-orange-700/30 hover:border-orange-500/50',
      iconColor: 'text-orange-400',
    },
    {
      id: 'orders-correlate',
      icon: HelpCircle,
      label: '納品書 + 仕様',
      description: '会社・地域から商品仕様まで一括取得',
      query: '宮城県の取引先に納品した商品の型番と仕様をまとめて教えてください',
      color: 'from-purple-600/20 to-purple-700/10 border-purple-700/30 hover:border-purple-500/50',
      iconColor: 'text-purple-400',
    },
  ],
}

const SCOPE_LABELS = {
  manual: { label: '社内マニュアル', icon: BookOpen, color: 'text-blue-400 bg-blue-900/30 border-blue-700/40' },
  personnel: { label: '人材検索', icon: Users, color: 'text-amber-400 bg-amber-900/30 border-amber-700/40' },
  orders: { label: '注文検索', icon: Package, color: 'text-emerald-400 bg-emerald-900/30 border-emerald-700/40' },
  web: { label: 'Web 検索', icon: Globe, color: 'text-purple-400 bg-purple-900/30 border-purple-700/40' },
}

function WelcomeScreen({ onQuickAction, searchScope = 'manual' }) {
  const actions = QUICK_ACTIONS_BY_SCOPE[searchScope] || QUICK_ACTIONS_BY_SCOPE.manual
  const scopeInfo = SCOPE_LABELS[searchScope] || SCOPE_LABELS.manual
  const ScopeIcon = scopeInfo.icon

  return (
    <div className="max-w-2xl mx-auto w-full flex flex-col items-center justify-center min-h-full py-12 px-4">
      {/* ロゴ・タイトル */}
      <div className="flex flex-col items-center mb-8">
        <div className="w-16 h-16 bg-brand-600 rounded-2xl flex items-center justify-center mb-4 shadow-lg shadow-brand-900/50">
          <Brain size={32} className="text-white" />
        </div>
        <h2 className="text-2xl font-bold text-white mb-2">社内AIアシスタント</h2>

        {/* 現在の検索スコープバッジ */}
        <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-medium mt-1 ${scopeInfo.color}`}>
          <ScopeIcon size={12} />
          <span>{scopeInfo.label}を検索中</span>
        </div>

        <p className="text-surface-400 text-center text-sm max-w-md leading-relaxed mt-3">
          {searchScope === 'manual' && '社内マニュアル・規程だけを AI が検索します。他のカテゴリは出りません。'}
          {searchScope === 'personnel' && '社員のスキル・経験・資格だけを AI が検索します。マニュアルは出りません。'}
          {searchScope === 'orders' && '47都道府県分の納品書と4製品の仕様書から、会社名・都道府県・型番を組み合わせて検索します。'}
          {searchScope === 'web' && 'インターネット上の最新情報を AI が検索します。'}
        </p>
      </div>

      {/* クイックアクションカード */}
      <div className="grid grid-cols-2 gap-3 w-full">
        {actions.map(action => (
          <button
            key={action.id}
            onClick={() => onQuickAction(action.query)}
            className={`
              flex flex-col items-start gap-3 p-4 rounded-2xl border bg-gradient-to-br
              transition-all duration-200 text-left group hover:scale-105 active:scale-100
              ${action.color}
            `}
          >
            <div className="w-9 h-9 rounded-xl bg-surface-800/50 flex items-center justify-center">
              <action.icon size={18} className={action.iconColor} />
            </div>
            <div>
              <p className="text-sm font-semibold text-white mb-0.5">{action.label}</p>
              <p className="text-xs text-surface-400">{action.description}</p>
            </div>
          </button>
        ))}
      </div>

    </div>
  )
}

export default WelcomeScreen
