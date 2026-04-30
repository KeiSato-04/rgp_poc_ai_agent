"""
DeliveryNote 用の JSON + PDF データを生成するスクリプト。

出力:
  out/DeliveryNote/delivery_<NN>.json                 (47 都道府県分・KB 用)
  out/DeliveryNote/delivery_<NN>.json.metadata.json   (Bedrock KB sidecar)
  out/DeliveryNote/delivery_<NN>.pdf                  (ユーザー表示用 PDF)
  out/DeliveryNote/manual/manual_<MODEL>.json         (4 製品分・KB 用)
  out/DeliveryNote/manual/manual_<MODEL>.json.metadata.json
  out/DeliveryNote/manual/manual_<MODEL>.pdf          (ユーザー表示用 PDF)

PDF にはサイドカーを付与しない (KB の category=orders フィルタで除外)。
KB は JSON のみインデックス、UI は PDF を presigned URL で表示する。

依存: reportlab (Adobe-Japan1 内蔵 CIDFont で日本語表示)
  pip install reportlab

S3 へは:
  aws s3 sync out/DeliveryNote/ s3://sato-agent-study-document/DeliveryNote/ --profile AWSStudy
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

# 日本語 CIDFont (reportlab 同梱)
pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
pdfmetrics.registerFont(UnicodeCIDFont("HeiseiMin-W3"))
JP_FONT = "HeiseiKakuGo-W5"
JP_FONT_MIN = "HeiseiMin-W3"

# 出力先 (リポジトリ内一時ディレクトリ)
OUT_ROOT = Path(__file__).resolve().parent / "out" / "DeliveryNote"
OUT_MANUAL = OUT_ROOT / "manual"

# 47 都道府県 (北 → 南)
PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県",
    "岐阜県", "静岡県", "愛知県", "三重県",
    "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県",
    "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県",
    "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]

# 4 製品 (型番 / 商品名 / 単価)
PRODUCTS = [
    {
        "model_number": "A-100",
        "product_name": "商品A",
        "category": "電動工具",
        "unit_price": 15000,
        "overview": "高性能かつ使いやすさを重視した家庭用電動工具です。AC100V 50W の省電力設計。",
        "usage": [
            "電源を接続します。",
            "スイッチを入れます。",
            "必要に応じて回転数を調整します。",
        ],
        "safety": ["水濡れ厳禁", "分解禁止", "異常時は使用停止"],
        "specifications": {"電源": "AC100V", "消費電力": "50W", "重量": "1kg"},
    },
    {
        "model_number": "B-200",
        "product_name": "商品B",
        "category": "計測器",
        "unit_price": 8000,
        "overview": "工場・現場で使える携帯型計測器。誤差 ±1% 以内で精密測定が可能。",
        "usage": [
            "電池を装着します。",
            "電源ボタンを長押しします。",
            "対象物に当てて値を読み取ります。",
        ],
        "safety": ["落下注意", "高温多湿を避ける", "強い磁場の近くで使用しない"],
        "specifications": {"電源": "単3電池×2", "測定範囲": "0〜200℃", "重量": "0.4kg"},
    },
    {
        "model_number": "C-300",
        "product_name": "商品C",
        "category": "梱包資材",
        "unit_price": 2000,
        "overview": "業務用の高強度梱包資材。リサイクル可能な素材で環境にも配慮。",
        "usage": [
            "対象物のサイズに合わせて切り出します。",
            "添付の専用テープで固定します。",
        ],
        "safety": ["切断時は手袋着用", "火気厳禁", "湿気の多い場所での長期保管を避ける"],
        "specifications": {"材質": "段ボール+緩衝材", "耐荷重": "20kg", "サイズ": "60×40×30cm"},
    },
    {
        "model_number": "D-400",
        "product_name": "商品D",
        "category": "オフィス機器",
        "unit_price": 35000,
        "overview": "オフィス向け業務用シュレッダー。クロスカット方式でセキュリティも安心。",
        "usage": [
            "電源コードを差し込みます。",
            "電源スイッチをONにします。",
            "投入口に書類を投入します。",
        ],
        "safety": ["指を投入口に近付けない", "連続運転は30分以内", "定期的にオイル注油"],
        "specifications": {"電源": "AC100V", "消費電力": "300W", "重量": "12kg"},
    },
]

COMPANY_TEMPLATES = [
    "株式会社{pref}{suffix}",
    "{pref}産業株式会社",
    "{pref_short}{suffix}株式会社",
    "有限会社{pref_short}{suffix}",
]
COMPANY_SUFFIXES = ["商事", "工業", "サービス", "テクノ", "物流", "電機", "資材", "システム"]


def short_pref(pref: str) -> str:
    """都道府県名から県・府・都・道を除去した略称"""
    for s in ("都", "道", "府", "県"):
        if pref.endswith(s):
            return pref[:-1]
    return pref


def generate_delivery_notes() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20260428)
    base_date = "2026-04-"
    for idx, pref in enumerate(PREFECTURES, start=1):
        # 1〜3 商品をランダムに含める
        n_items = rng.randint(1, 3)
        chosen = rng.sample(PRODUCTS, n_items)
        items = []
        for p in chosen:
            qty = rng.randint(1, 30)
            items.append({
                "product_name": p["product_name"],
                "model_number": p["model_number"],
                "quantity": qty,
                "unit_price": p["unit_price"],
                "amount": qty * p["unit_price"],
            })
        company_tpl = rng.choice(COMPANY_TEMPLATES)
        suffix = rng.choice(COMPANY_SUFFIXES)
        company = company_tpl.format(pref=pref, pref_short=short_pref(pref), suffix=suffix)
        day = (idx % 28) + 1
        delivery = {
            "delivery_id": f"DN-2026-{idx:03d}",
            "delivery_date": f"{base_date}{day:02d}",
            "prefecture": pref,
            "company_name": company,
            "items": items,
            "total_amount": sum(i["amount"] for i in items),
            "remarks": f"{pref}向け定期納品",
        }
        out_path = OUT_ROOT / f"delivery_{idx:02d}.json"
        out_path.write_text(json.dumps(delivery, ensure_ascii=False, indent=2), encoding="utf-8")

        # Bedrock KB 用 sidecar
        models = [i["model_number"] for i in items]
        meta = {
            "metadataAttributes": {
                "category": "orders",
                "documentType": "delivery_note",
                "prefecture": pref,
                "company": company,
                "deliveryDate": delivery["delivery_date"],
                "models": models,
            }
        }
        meta_path = OUT_ROOT / f"delivery_{idx:02d}.json.metadata.json"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        # PDF (ユーザー表示用)
        pdf_path = OUT_ROOT / f"delivery_{idx:02d}.pdf"
        _render_delivery_pdf(pdf_path, delivery)


def _render_delivery_pdf(path: Path, d: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    # ヘッダー
    c.setFont(JP_FONT, 20)
    c.drawString(20 * mm, h - 25 * mm, "納 品 書")
    c.setFont(JP_FONT_MIN, 10)
    c.drawRightString(w - 20 * mm, h - 20 * mm, f"納品書番号: {d['delivery_id']}")
    c.drawRightString(w - 20 * mm, h - 26 * mm, f"納品日: {d['delivery_date']}")

    # 取引先
    c.setFont(JP_FONT, 12)
    c.drawString(20 * mm, h - 45 * mm, f"納品先: {d['company_name']}  ({d['prefecture']})")
    c.line(20 * mm, h - 47 * mm, w - 20 * mm, h - 47 * mm)

    # 明細表
    y = h - 60 * mm
    c.setFont(JP_FONT, 11)
    headers = ["商品名", "型番", "数量", "単価", "金額"]
    col_x = [20, 70, 105, 130, 160]
    for x, label in zip(col_x, headers):
        c.drawString(x * mm, y, label)
    c.line(20 * mm, y - 2 * mm, w - 20 * mm, y - 2 * mm)
    y -= 8 * mm
    c.setFont(JP_FONT_MIN, 11)
    for item in d["items"]:
        c.drawString(col_x[0] * mm, y, str(item["product_name"]))
        c.drawString(col_x[1] * mm, y, str(item["model_number"]))
        c.drawRightString((col_x[2] + 15) * mm, y, f"{item['quantity']}")
        c.drawRightString((col_x[3] + 22) * mm, y, f"¥{item['unit_price']:,}")
        c.drawRightString((col_x[4] + 30) * mm, y, f"¥{item['amount']:,}")
        y -= 7 * mm

    # 合計
    c.line(20 * mm, y - 1 * mm, w - 20 * mm, y - 1 * mm)
    y -= 8 * mm
    c.setFont(JP_FONT, 13)
    c.drawRightString((col_x[4] + 30) * mm, y, f"合計金額: ¥{d['total_amount']:,}")

    # 備考
    y -= 18 * mm
    c.setFont(JP_FONT_MIN, 10)
    c.drawString(20 * mm, y, f"備考: {d.get('remarks', '')}")

    c.showPage()
    c.save()


def generate_product_manuals() -> None:
    OUT_MANUAL.mkdir(parents=True, exist_ok=True)
    for p in PRODUCTS:
        manual = {
            "model_number": p["model_number"],
            "product_name": p["product_name"],
            "category": p["category"],
            "overview": p["overview"],
            "usage": p["usage"],
            "safety": p["safety"],
            "specifications": p["specifications"],
            "standard_unit_price": p["unit_price"],
        }
        out_path = OUT_MANUAL / f"manual_{p['model_number']}.json"
        out_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2), encoding="utf-8")
        meta = {
            "metadataAttributes": {
                "category": "orders",
                "documentType": "product_manual",
                "modelNumber": p["model_number"],
                "productName": p["product_name"],
            }
        }
        meta_path = OUT_MANUAL / f"manual_{p['model_number']}.json.metadata.json"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        # PDF (ユーザー表示用)
        pdf_path = OUT_MANUAL / f"manual_{p['model_number']}.pdf"
        _render_manual_pdf(pdf_path, manual)


def _render_manual_pdf(path: Path, m: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont(JP_FONT, 18)
    c.drawString(20 * mm, h - 25 * mm, f"取扱説明書 - {m['product_name']} ({m['model_number']})")
    c.setFont(JP_FONT_MIN, 10)
    c.drawString(20 * mm, h - 32 * mm, f"カテゴリ: {m['category']}  /  標準単価: ¥{m['standard_unit_price']:,}")

    y = h - 45 * mm
    c.setFont(JP_FONT, 13)
    c.drawString(20 * mm, y, "■ 概要")
    y -= 7 * mm
    c.setFont(JP_FONT_MIN, 11)
    for line in _wrap(m["overview"], 50):
        c.drawString(22 * mm, y, line)
        y -= 6 * mm

    y -= 4 * mm
    c.setFont(JP_FONT, 13)
    c.drawString(20 * mm, y, "■ 使用手順")
    y -= 7 * mm
    c.setFont(JP_FONT_MIN, 11)
    for i, step in enumerate(m["usage"], 1):
        c.drawString(22 * mm, y, f"{i}. {step}")
        y -= 6 * mm

    y -= 4 * mm
    c.setFont(JP_FONT, 13)
    c.drawString(20 * mm, y, "■ 安全上の注意")
    y -= 7 * mm
    c.setFont(JP_FONT_MIN, 11)
    for s in m["safety"]:
        c.drawString(22 * mm, y, f"・{s}")
        y -= 6 * mm

    y -= 4 * mm
    c.setFont(JP_FONT, 13)
    c.drawString(20 * mm, y, "■ 仕様")
    y -= 7 * mm
    c.setFont(JP_FONT_MIN, 11)
    for k, v in m["specifications"].items():
        c.drawString(22 * mm, y, f"{k}: {v}")
        y -= 6 * mm

    c.showPage()
    c.save()


def _wrap(text: str, n: int):
    return [text[i : i + n] for i in range(0, len(text), n)] or [""]



if __name__ == "__main__":
    generate_delivery_notes()
    generate_product_manuals()
    print(f"Generated {len(PREFECTURES)} delivery notes + {len(PRODUCTS)} product manuals under {OUT_ROOT}")
