"""新着が増えたら Gmail で自分宛てに知らせる（GitHub Actions から動く）。

宛先とアプリパスワードはリポジトリの Secrets（MAIL_ADDRESS / GMAIL_APP_PASSWORD）に置く。
このリポジトリは公開なので、アドレスをファイルに書かない。
"""
import json
import os
import smtplib
import subprocess
import sys
from email.header import Header
from email.mime.text import MIMEText

SITE = "https://upopotennis-gif.github.io/daigaku-nyushi-news/"
ORDER = {"緊急": 0, "合格発表・手続": 1, "一般・共テ": 2}


def load_at(rev):
    try:
        out = subprocess.run(["git", "show", f"{rev}:data/items.json"],
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)
    except Exception:
        return []


def build(new, test):
    urgent = [i for i in new if i.get("cat") == "緊急"]
    univs = list(dict.fromkeys(i["univ"] for i in new))
    head = "、".join(univs[:6]) + ("ほか" if len(univs) > 6 else "")
    subject = f"大学入試 新着{len(new)}件"
    if urgent:
        subject = f"【緊急あり】{subject}（うち緊急{len(urgent)}件）"
    subject += f"：{head}"
    if test:
        subject = "［テスト送信］" + subject

    lines = [f"大学入試 新着情報に {len(new)} 件が載りました。", SITE, ""]
    for i in sorted(new, key=lambda x: (ORDER.get(x.get("cat"), 9), x["univ"])):
        lines.append(f"■ {i['univ']}［{i.get('cat', '')}］{i['title']}")
        if i.get("summary"):
            lines.append(f"  {i['summary']}")
        lines.append(f"  掲載 {i.get('date', '')}　{i['url']}")
        lines.append("")
    return subject, "\n".join(lines)


def main():
    before = os.environ.get("BEFORE", "")
    test = os.environ.get("TEST") == "true"
    dry = os.environ.get("DRY") == "1"
    now = json.load(open("data/items.json", encoding="utf-8"))

    if test:
        latest = max((i.get("found", "") for i in now), default="")
        new = [i for i in now if i.get("found") == latest]
    else:
        if not before or set(before) == {"0"}:
            print("比べる前の版がないので送らない")
            return
        old_ids = {i["id"] for i in load_at(before)}
        new = [i for i in now if i["id"] not in old_ids]

    if not new:
        print("新着なし。送らない")
        return

    subject, body = build(new, test)
    if dry:
        print(subject)
        print(body)
        return

    addr = os.environ.get("MAIL_ADDRESS")
    pw = os.environ.get("GMAIL_APP_PASSWORD")
    if not addr or not pw:
        print("Secrets（MAIL_ADDRESS / GMAIL_APP_PASSWORD）が未設定なので送らない", file=sys.stderr)
        sys.exit(1)

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = addr
    msg["To"] = addr
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(addr, pw.replace(" ", ""))
        s.send_message(msg)
    print(f"送信しました：{subject}")


main()
