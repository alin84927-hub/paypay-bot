import datetime
import os
import time
import feedparser
from google import genai
import requests
import yfinance as yf

# ==========================================
# 環境変数（GitHub Secrets）からキーとURLを取得
# ==========================================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")

client = genai.Client(api_key=GEMINI_API_KEY)


def get_sp500_status():
  """S&P500の直近値動きと過去1年の最大下落率を取得"""
  ticker = yf.Ticker("^GSPC")
  df = ticker.history(period="1y")
  df["pct"] = df["Close"].pct_change() * 100

  latest_price = df["Close"].iloc[-1]
  latest_pct = df["pct"].iloc[-1]
  worst_pct = df["pct"].min()

  return (
      f"最新終値: {latest_price:.2f}pt / 前日比: {latest_pct:+.2f}% /"
      f" 過去1年最大下落率: {worst_pct:.2f}%"
  )


def get_market_news():
  """経済・株式の最新ニュース見出しを取得"""
  rss_url = "https://google.com"
  feed = feedparser.parse(rss_url)
  titles = [f"・{entry.title}" for entry in feed.entries[:10]]
  return "\n".join(titles)


def judge_course(today_str, sp500_info, news_info):
  """X投稿のルールに基づきAIがコース切り替えを判定（混雑時リトライ機能付き）"""
  prompt = f"""
あなたはPayPayポイント運用の切り替えタイミングを監視するアシスタントです。
以下の【運用ルール】と【本日の市場データ】を照らし合わせ、今日コースを切り替えるべきか判定してください。

【運用ルール】
1. 基本は「チャレンジコース（株価上昇狙い）」を維持。
2. ニュースに「株高・億り人・投資ブーム」などの楽観的な話題が溢れ、かつ時期が「四半期末の月中（3月・6月・9月・12月の10日〜20日頃）」であれば「逆チャレンジコース」への切り替えを検討。
3. ニュースに「経済破綻・世界恐慌・大暴落」などの悲観論が広がり、「過去1年最大級の下落幅」を記録した翌日であれば「チャレンジコース」への切り替えを検討。
4. 上記2・3に当てはまらない日は「様子見（現状維持）」とする。

【本日の市場データ】
・日付: {today_str}
・S&P500状況: {sp500_info}
・最新ニュース:
{news_info}

【出力フォーマット】
■ 判定結果：（「様子見（現状維持）」「逆チャレンジへ切り替え検討」「チャレンジへ切り替え検討」のいずれか）
■ 判定理由：（3行以内で分かりやすく）
■ 本日のS&P500状況：（数値を簡潔に）
"""
  models_to_try = [
      "gemini-3.8-flash-lite",
      "gemini-3.8-flash",
      "gemini-3.8-flash-lite",
  ]
  for model_name in models_to_try:
    try:
      response = client.models.generate_content(
          model=model_name, contents=prompt
      )
      return response.text
    except Exception:
      print(f"{model_name} が混雑中のため5秒後に別のモデルで再試行します...")
      time.sleep(5)

  return "現在AIサーバーが大変混雑しているため判定できませんでした。"


def send_discord(text):
  """Discordに通知を送信"""
  if not DISCORD_WEBHOOK_URL:
    print("エラー: DISCORD_WEBHOOK_URL が設定されていません。")
    return
  payload = {"content": text}
  requests.post(DISCORD_WEBHOOK_URL, json=payload)


if __name__ == "__main__":
  # 日本時間（JST）で今日の日付を取得
  jst = datetime.timezone(datetime.timedelta(hours=9))
  today = datetime.datetime.now(jst).strftime("%Y年%m月%d日")

  sp500_data = get_sp500_status()
  news_data = get_market_news()

  result = judge_course(today, sp500_data, news_data)

  message = f"📊 **PayPayポイント運用 チェック ({today})**\n\n{result}"
  print(message)
  send_discord(message)
