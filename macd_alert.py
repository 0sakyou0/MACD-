"""ドル円 1時間足 MACDクロス通知(メール)

直近で「確定した」1時間足でMACDとシグナルがクロスしたらメールを送る。
GitHub Actionsで毎時実行する前提。
"""
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

import pandas as pd
import yfinance as yf

SYMBOL = "USDJPY=X"
FAST, SLOW, SIGNAL = 12, 26, 9
JST = timezone(timedelta(hours=9))


def fetch_closed_bars() -> pd.DataFrame:
    df = yf.Ticker(SYMBOL).history(period="10d", interval="1h")
    if df.empty:
        raise RuntimeError("価格データを取得できませんでした")
    now = datetime.now(timezone.utc)
    # 最後の足がまだ形成中なら除外する
    if df.index[-1].to_pydatetime() + timedelta(hours=1) > now:
        df = df.iloc[:-1]
    return df


def add_macd(df: pd.DataFrame) -> pd.DataFrame:
    close = df["Close"]
    df["macd"] = close.ewm(span=FAST, adjust=False).mean() - close.ewm(
        span=SLOW, adjust=False
    ).mean()
    df["signal"] = df["macd"].ewm(span=SIGNAL, adjust=False).mean()
    df["diff"] = df["macd"] - df["signal"]
    return df


def detect_cross(df: pd.DataFrame):
    prev, cur = df["diff"].iloc[-2], df["diff"].iloc[-1]
    if prev <= 0 < cur:
        return "ゴールデンクロス(上昇転換)"
    if prev >= 0 > cur:
        return "デッドクロス(下落転換)"
    return None


def send_mail(subject: str, body: str) -> None:
    user = os.environ["MAIL_USER"]
    password = os.environ["MAIL_PASS"]
    to = os.environ.get("MAIL_TO", user)
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(user, password)
        server.send_message(msg)


def main() -> int:
    if os.environ.get("TEST_MAIL") == "true":
        send_mail("【テスト】MACDアラート", "メール送信のテストです。")
        print("テストメールを送信しました")
        return 0

    df = add_macd(fetch_closed_bars())
    last = df.iloc[-1]
    bar_time = df.index[-1].tz_convert(JST).strftime("%m/%d %H:%M")
    print(
        f"足の開始 {bar_time} JST / 終値 {last['Close']:.3f} / "
        f"MACD {last['macd']:.4f} / Signal {last['signal']:.4f}"
    )

    cross = detect_cross(df)
    if cross:
        subject = f"【USD/JPY 1時間足】MACD {cross}"
        body = (
            f"{cross}\n"
            f"対象の足: {bar_time} JST 開始の1時間足\n"
            f"終値: {last['Close']:.3f}\n"
            f"MACD: {last['macd']:.4f}\n"
            f"Signal: {last['signal']:.4f}\n\n"
            "※売買判断はGMO外貨のチャートで確認してください。"
        )
        send_mail(subject, body)
        print("通知しました:", cross)
    else:
        print("クロスなし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
