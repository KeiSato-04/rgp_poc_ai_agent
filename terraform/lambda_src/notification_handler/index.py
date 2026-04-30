"""
Notification Handler Lambda
メール(SES)・Slack Webhook・Teams Webhook への通知送信
"""
import json
import os
import logging
import urllib.request

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

ses = boto3.client("ses", region_name=os.environ.get("AWS_REGION_NAME", "ap-northeast-1"))
SES_FROM_EMAIL = os.environ.get("SES_FROM_EMAIL", "kei.sato@regrit-p.com")


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")

    if method == "OPTIONS":
        return _response(200, {})

    if method == "POST" and "/notify-verify" in path:
        return handle_verify_email(event)

    if method == "GET" and "/notify-verify" in path:
        return handle_check_verification(event)

    if method == "POST" and "/notify" in path:
        return handle_notify(event)

    return _response(404, {"error": "Not Found"})


def handle_verify_email(event):
    """画面から送られたメアドに SES 検証メールを送信する。"""
    try:
        body = json.loads(event.get("body", "{}"))
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})
    email = (body.get("email") or "").strip()
    if not email or "@" not in email:
        return _response(400, {"error": "有効なメールアドレスを指定してください"})
    try:
        attrs = ses.get_identity_verification_attributes(Identities=[email])
        status = (attrs.get("VerificationAttributes", {}).get(email, {}) or {}).get("VerificationStatus")
        if status == "Success":
            return _response(200, {"message": "このメールはすでに検証済みです", "status": "Success"})
        ses.verify_email_identity(EmailAddress=email)
        logger.info(f"Verification email sent to {email}")
        return _response(200, {
            "message": f"{email} に検証メールを送信しました。受信トレイを確認し、認証リンクをクリックしてください。",
            "status": status or "Pending",
        })
    except ClientError as e:
        msg = e.response.get("Error", {}).get("Message", str(e))
        logger.error(f"verify_email_identity error: {msg}", exc_info=True)
        return _response(500, {"error": f"検証メールの送信に失敗しました: {msg}"})


def handle_check_verification(event):
    """?email=xxx で SES 検証ステータスを返す。"""
    qs = event.get("queryStringParameters") or {}
    email = (qs.get("email") or "").strip()
    if not email:
        return _response(400, {"error": "email クエリパラメータが必要です"})
    try:
        attrs = ses.get_identity_verification_attributes(Identities=[email])
        status = (attrs.get("VerificationAttributes", {}).get(email, {}) or {}).get("VerificationStatus") or "NotStarted"
        return _response(200, {"email": email, "status": status})
    except ClientError as e:
        msg = e.response.get("Error", {}).get("Message", str(e))
        return _response(500, {"error": msg})


def handle_notify(event):
    try:
        body = json.loads(event.get("body", "{}"))
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})

    notify_type = body.get("type")  # "email" | "slack" | "teams"
    content = body.get("content", "")
    subject = body.get("subject", "AIアシスタントからの共有")
    config = body.get("config", {})

    if not notify_type or not content:
        return _response(400, {"error": "type と content は必須です"})

    try:
        if notify_type == "email":
            email = config.get("email")
            if not email:
                return _response(400, {"error": "メールアドレスを設定してください"})
            _send_email(email, subject, content)
            logger.info(f"Email sent to {email}")

        elif notify_type == "slack":
            webhook = config.get("slackWebhook")
            if not webhook:
                return _response(400, {"error": "Slack Webhook URL を設定してください"})
            _send_slack(webhook, content)
            logger.info("Slack notification sent")

        elif notify_type == "teams":
            webhook = config.get("teamsWebhook")
            if not webhook:
                return _response(400, {"error": "Teams Webhook URL を設定してください"})
            _send_teams(webhook, content)
            logger.info("Teams notification sent")

        else:
            return _response(400, {"error": f"不明な通知タイプ: {notify_type}"})

        return _response(200, {"message": f"{notify_type} に通知を送信しました"})

    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        msg = e.response.get("Error", {}).get("Message", "")
        logger.error(f"Notification error ({notify_type}): {code} {msg}", exc_info=True)
        if code == "MessageRejected" and "not verified" in msg.lower():
            # 「not verified」エラーの際は可能ならその場で検証メールを自動送信し UX を改善する
            # メッセージから未検証のアドレスを抽出 (「Email address is not verified. The following identities failed the check in region XX: a@b, c@d」)
            unverified = []
            try:
                import re as _re
                m = _re.search(r"failed the check[^:]*:\s*([^.\n]+)", msg)
                if m:
                    unverified = [s.strip() for s in m.group(1).split(",") if "@" in s]
            except Exception:
                pass
            sent = []
            for addr in unverified:
                # 送信元 (FROM) は判断したい —— 送信先だけ自動検証する
                if addr == SES_FROM_EMAIL:
                    continue
                try:
                    ses.verify_email_identity(EmailAddress=addr)
                    sent.append(addr)
                except ClientError:
                    pass
            if sent:
                hint = (
                    f"送信先 {', '.join(sent)} に検証メールを自動送信しました。"
                    "受信トレイを確認し、AWS からの検証リンクをクリックした後、もう一度送信してください。"
                )
            else:
                hint = (
                    "SES サンドボックスでは送信先アドレスの事前検証が必要です。設定画面の「検証メールを送る」ボタンを押してください。"
                    f"送信元={SES_FROM_EMAIL}"
                )
            return _response(400, {"error": f"メール送信に失敗: {hint}"})
        return _response(500, {"error": f"通知の送信に失敗しました: {msg or code}"})
    except Exception as e:
        logger.error(f"Notification error ({notify_type}): {e}", exc_info=True)
        return _response(500, {"error": f"通知の送信に失敗しました: {str(e)}"})


def _send_email(to_email, subject, content):
    html_content = content.replace("\n", "<br>")
    ses.send_email(
        Source=SES_FROM_EMAIL,
        Destination={"ToAddresses": [to_email]},
        Message={
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {
                "Text": {"Data": content, "Charset": "UTF-8"},
                "Html": {
                    "Data": f"""<html><body style="font-family:sans-serif;max-width:800px;margin:auto;padding:20px">
<h2 style="color:#3b82f6">AIアシスタント 共有メッセージ</h2>
<div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:16px;white-space:pre-wrap">{html_content}</div>
<p style="color:#94a3b8;font-size:12px;margin-top:20px">このメールは社内AIアシスタントから自動送信されました</p>
</body></html>""",
                    "Charset": "UTF-8",
                },
            },
        },
    )


def _send_slack(webhook_url, content):
    """Slack Webhook へ送信。

    Slack には 2 系統ある:
      1. クラシック Incoming Webhook (hooks.slack.com/services/...)
         → {"text":..., "attachments":[...]} を受け付ける
      2. Workflow Builder Webhook (hooks.slack.com/triggers/...)
         → ワークフロー定義の変数名 (例 text / message) しか受け取らない
    まずリッチ形式 (attachments 付き) を試し、失敗したらシンプルな
    {"text":...} と {"message":...} で順にフォールバックする。
    """
    is_workflow = "/triggers/" in webhook_url
    rich_payload = {
        "text": "📋 *AIアシスタント 共有メッセージ*",
        "attachments": [{
            "color": "#3b82f6",
            "text": content,
            "footer": "社内AIアシスタント",
        }],
    }
    text_payload = {"text": f"📋 AIアシスタント 共有メッセージ\n\n{content}"}
    message_payload = {"message": content}

    payloads = [text_payload, message_payload] if is_workflow else [rich_payload, text_payload, message_payload]
    last_err = None
    for payload in payloads:
        try:
            req = urllib.request.Request(
                webhook_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status in (200, 202):
                    return
                last_err = f"Slack webhook が {resp.status} を返しました"
        except urllib.error.HTTPError as e:
            last_err = f"Slack webhook HTTP {e.code}: {e.reason}"
            if e.code not in (400, 404, 405, 415, 422):
                raise
        except Exception as e:
            last_err = str(e)
            raise
    raise Exception(last_err or "Slack webhook 送信に失敗しました")


def _send_teams(webhook_url, content):
    """Teams Webhook へ送信。

    Microsoft の Webhook には 2 系統あるため URL で判別する:
      1. クラシック Office 365 Connector (outlook.office.com / *.webhook.office.com)
         → MessageCard 形式
      2. Workflows / Power Automate (*.logic.azure.com 等)
         → Adaptive Card を attachments で包んだ形式
    判別不可なら MessageCard を試し、405/400 等で失敗したら Adaptive Card にフォールバック。
    """
    is_workflows = ("logic.azure.com" in webhook_url) or ("powerautomate" in webhook_url)

    message_card = {
        "@type": "MessageCard",
        "@context": "https://schema.org/extensions",
        "summary": "AIアシスタント 共有メッセージ",
        "themeColor": "3b82f6",
        "title": "📋 AIアシスタント 共有メッセージ",
        "text": content,
    }
    adaptive_card = {
        "type": "message",
        "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "content": {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                "type": "AdaptiveCard",
                "version": "1.4",
                "body": [
                    {"type": "TextBlock", "text": "📋 AIアシスタント 共有メッセージ", "weight": "Bolder", "size": "Medium", "color": "Accent"},
                    {"type": "TextBlock", "text": content, "wrap": True, "separator": True},
                ],
            },
        }],
    }

    payloads = [adaptive_card, message_card] if is_workflows else [message_card, adaptive_card]
    last_err = None
    for payload in payloads:
        try:
            req = urllib.request.Request(
                webhook_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status in (200, 202):
                    return
                last_err = f"Teams webhook が {resp.status} を返しました"
        except urllib.error.HTTPError as e:
            # 405/400/415 等は別フォーマットで再試行
            last_err = f"Teams webhook HTTP {e.code}: {e.reason}"
            if e.code not in (400, 405, 415):
                raise
        except Exception as e:
            last_err = str(e)
            raise
    raise Exception(last_err or "Teams webhook 送信に失敗しました")


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Authorization,Content-Type",
            "Access-Control-Allow-Methods": "POST,OPTIONS",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }
