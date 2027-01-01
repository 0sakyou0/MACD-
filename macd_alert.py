"""ドル円 15分足 MACDヒストグラム反転通知(メール)
直近の確定足を複数本チェックし、未通知の反転をまとめて通知する。
"""
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

import pandas as pd
import yfinance as yf

SYMBOL = "USDJPY=X"
INTERVAL = "15m"
BAR_MINUTES = 15
FAST, SLOW, SIGNAL = 12, 26, 9
LOOKBACK = 8
STATE_FILE = "last_alert.txt"
JST = timezone(timedelta(hours=9))


def fetch_closed_bars() -> pd.DataFrame:
    df = yf.Ticker(SYMBOL).history(period="10d", interval=INTERVAL)
    if df.empty:
        raise RuntimeError("価格データを取得できませんでした")
    now = datetime.now(timezone.utc)
    if df.index[-1].to_pydatetime() + timedelta(minutes=BAR_MINUTES) > now:
        df = df.iloc[:-1]
    return df


def add_macd(df: pd.DataFrame) -> pd.DataFrame:
    close = df["Close"]
    df["macd"] = close.ewm(span=FAST, adjust=False).mean() - close.ewm(
        span=SLOW, adjust=False
    ).mean()
    df["signal"] = df["macd"].ewm(span=SIGNAL, adjust=False).mean()
    df["hist"] = df["macd"] - df["signal"]
    return df


def find_reversals(df: pd.DataFrame):
    result = []
    for i in range(len(df) - LOOKBACK, len(df)):
        d_prev = df["hist"].iloc[i - 1] - df["hist"].iloc[i - 2]
        d_cur = df["hist"].iloc[i] - df["hist"].iloc[i - 1]
        if d_prev <= 0 < d_cur:
            result.append((df.index[i], "ヒストグラム上向き反転(買い方向)", df.iloc[i]))
        elif d_prev >= 0 > d_cur:
            result.append((df.index[i], "ヒストグラム下向き反転(売り方向)", df.iloc[i]))
    return result


def read_state():
    try:
        with open(STATE_FILE) as f:
            return pd.Timestamp(f.read().strip())
    except (FileNotFoundError, ValueError):
        return pd.Timestamp(datetime.now(timezone.utc) - timedelta(hours=1))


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
    print(
        f"最新の確定足 {df.index[-1].tz_convert(JST):%m/%d %H:%M} JST / "
        f"終値 {last['Close']:.3f} / ヒストグラム {last['hist']:.4f}"
    )

    cutoff = read_state()
    new = [c for c in find_reversals(df) if c[0] > cutoff]
    if not new:
        print("未通知の反転なし")
        return 0

    lines = []
    for t, label, row in new:
        lines.append(
            f"{label}\n"
            f"  足の開始: {t.tz_convert(JST):%m/%d %H:%M} JST\n"
            f"  終値: {row['Close']:.3f}\n"
            f"  ヒストグラム: {row['hist']:.4f}\n"
        )
    body = "\n".join(lines) + "\n※売買判断はGMO外貨のチャートで確認してください。"
    send_mail(f"【USD/JPY 15分足】MACD {new[-1][1]}", body)
    with open(STATE_FILE, "w") as f:
        f.write(new[-1][0].isoformat())
    print(f"{len(new)}件通知しました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
