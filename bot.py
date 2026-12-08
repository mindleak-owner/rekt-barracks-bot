import os, time, sqlite3, requests, threading, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
try:
    ADMIN_ID = int(os.getenv("ADMIN_ID", "89497687").strip() or "0")
except:
    ADMIN_ID = 0
CHANNEL_ID = os.getenv("CHANNEL_ID", "-1005638418965").strip()
PAY_WALLET = os.getenv("PAY_WALLET", "THVZj6vWz663ddffFX3RUUJKQuSJ6LD9Zb").strip()
PRICE_FOUNDER = "4.9 USDT"
PRICE_MONTH = "9.9 USDT"

if not BOT_TOKEN:
    print("ERROR: Set BOT_TOKEN env from @BotFather for @RektBarracksBot")

API = f"https://api.telegram.org/bot{BOT_TOKEN}/" if BOT_TOKEN else ""
DB = os.path.join(os.path.dirname(__file__), "users.db")
con = sqlite3.connect(DB, check_same_thread=False)
con.execute("""CREATE TABLE IF NOT EXISTS users(
user_id INTEGER PRIMARY KEY, srb TEXT, points INT DEFAULT 0,
streak INT DEFAULT 0, paid INT DEFAULT 0, missions_done INT DEFAULT 0,
guard_until TEXT DEFAULT '')""")
con.execute("""CREATE TABLE IF NOT EXISTS posts(
id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
kind TEXT, text TEXT, status TEXT DEFAULT 'pending')""")
con.execute("""CREATE TABLE IF NOT EXISTS duels(
id INTEGER PRIMARY KEY AUTOINCREMENT, p1 INTEGER, p2 INTEGER,
status TEXT DEFAULT 'open', created TEXT DEFAULT '')""")
con.commit()

states = {}
duel_queue = []

MISSIONS = [
"Today: max 2 trades. No leverage above 5x. Report DONE or FAIL.",
"Today: no trading after midnight. If stopped twice, close the app.",
"Today: write your stop BEFORE entry. No stop = no trade.",
"Today: 1% risk max per trade. Send your calc to /court if unsure.",
"Today: after a loss, 30 min away from phone. No revenge.",
"Today: no new altcoins. Only BTC/ETH + 1 hot coin.",
"Today: journal every trade in 3 lines. No journal = fail.",
"Today: if 2 stops hit, you are DONE for today. Use /guard.",
"Today: spot only, no futures. Practice patience.",
"Today: no moving stop loss. Ever. Report honestly.",
"Today: 60 sec before entry, answer /guard questions.",
"Today: no trade in first 15 min after big news.",
"Today: help one soldier in chat. Discipline is contagious.",
"Today: read 3 posts from Museum of Mistakes before trading.",
]

RANKS = [(0,"Private Zero"),(7,"Private First"),(15,"Corporal"),(30,"Sergeant"),(50,"Lieutenant"),(80,"Captain"),(120,"Major"),(180,"General")]

def rank_for(p):
    r = RANKS[0][1]
    for th, name in RANKS:
        if p >= th: r = name
    return r

WELCOME = """🏴 Welcome to Rekt Barracks — Discipline Bootcamp

We don't sell signals. We train discipline.

You get soldier ID like SRB-101. Everything in HQ is posted with that ID, not your name.

3 days FREE missions, then private HQ:
daily mission, duel, prison, Friday court, monthly promotion.

Commands:
/mission - today's 60-sec mission
/duel - join 7-day duel
/court - submit your worst trade for Friday court
/guard - lock yourself after 2 stops
/rank - my ID, rank, points
/join - enter private HQ (4.9 USDT founder)

Educational & entertainment. Not financial advice."""

JOIN_TEXT = f"""🏴 Enter the HQ (Founder: {PRICE_FOUNDER} first month, then {PRICE_MONTH})

1. Send {PRICE_FOUNDER} USDT-TRC20 to:
`{PAY_WALLET}`

View: https://tronscan.org/#/address/{PAY_WALLET}
Only USDT-TRC20. Check first/last: THVJ...9Zb

2. Send your TX hash here (or screenshot + hash).
3. You get a one-time invite link within 12h.

Rule: if you never got liquidated, this club is NOT for you."""

KB = {"keyboard": [
[{"text":"🎯 Mission"}, {"text":"⚔️ Duel"}],
[{"text":"⚖️ Court"}, {"text":"🔒 Guard"}],
[{"text":"🏴 Join HQ"}, {"text":"📊 My Rank"}]
], "resize_keyboard": True}

def api(method, data=None):
    if not API: return {}
    try:
        r = requests.post(API+method, json=data, timeout=30)
        return r.json()
    except Exception as e:
        print("api err", e); return {}

def send_msg(chat, text, md=True):
    import json
    d = {"chat_id": chat, "text": text[:4000], "reply_markup": json.dumps(KB)}
    if md: d["parse_mode"] = "Markdown"
    return api("sendMessage", d)

def send_channel(text):
    if not CHANNEL_ID: return {}
    return api("sendMessage", {"chat_id": CHANNEL_ID, "text": text[:4000], "parse_mode": "Markdown"})

def get_user(uid):
    cur = con.execute("SELECT srb,points,streak,paid,missions_done FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    if not row:
        cnt = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        srb = f"SRB-{101+cnt}"
        con.execute("INSERT INTO users(user_id,srb) VALUES(?,?)", (uid, srb))
        con.commit()
        return [srb,0,0,0,0]
    return list(row)

def add_points(uid, n):
    get_user(uid)
    con.execute("UPDATE users SET points=points+?, missions_done=missions_done+? WHERE user_id=?", (n, 1 if n>0 else 0, uid))
    con.commit()

def mission_today():
    idx = datetime.date.today().timetuple().tm_yday % len(MISSIONS)
    return MISSIONS[idx]

def handle(uid, chat, text):
    srb, pts, streak, paid, done = get_user(uid)
    cmd = text.split("@")[0].split(" ")[0].strip() if text else ""
    st = states.get(uid, {})

    if cmd == "/id":
        return send_msg(chat, f"Your ID: `{uid}`\nSRB: `{srb}`\nChannel: `{CHANNEL_ID}`")
    if cmd == "/start":
        states[uid] = {}
        return send_msg(chat, WELCOME + f"\n\nYour soldier ID: `{srb}`\nRank: {rank_for(pts)} ({pts} pts)")
    if cmd in ("/help",):
        return send_msg(chat, WELCOME)
    if cmd in ("/rank",) or text == "📊 My Rank":
        return send_msg(chat, f"🎖 `{srb}`\nRank: {rank_for(pts)}\nPoints: {pts}\nMissions: {done}\nPaid: {'yes ✅' if paid else 'no — /join'}")
    if cmd in ("/mission",) or text == "🎯 Mission":
        states[uid] = {"step": "await_mission_done"}
        return send_msg(chat, f"🎯 Mission today:\n{mission_today()}\n\nReply `DONE` if completed, `FAIL` if not.")
    if st.get("step") == "await_mission_done" and text.strip().upper() in ("DONE","FAIL"):
        if text.strip().upper() == "DONE":
            add_points(uid, 1)
            con.execute("UPDATE users SET streak=streak+1 WHERE user_id=?", (uid,)); con.commit()
            states[uid] = {}
            s2, p2, _, _, _ = get_user(uid)
            try: send_channel(f"✅ `{s2}` completed mission (+1 discipline) — {rank_for(p2)}")
            except: pass
            return send_msg(chat, f"Recorded ✅ +1. Rank: {rank_for(p2)} ({p2} pts). See you tomorrow soldier.")
        else:
            con.execute("UPDATE users SET streak=0 WHERE user_id=?", (uid,)); con.commit()
            states[uid] = {}
            return send_msg(chat, "Recorded. Honesty = discipline. Tomorrow again.")
    if cmd in ("/duel",) or text == "⚔️ Duel":
        if uid in duel_queue:
            return send_msg(chat, "Already in queue. Waiting for opponent...")
        if duel_queue:
            opp = duel_queue.pop(0)
            con.execute("INSERT INTO duels(p1,p2,created) VALUES(?,?,?)", (opp, uid, str(datetime.date.today())))
            con.commit()
            s_opp = con.execute("SELECT srb FROM users WHERE user_id=?", (opp,)).fetchone()
            o_srb = s_opp[0] if s_opp else str(opp)
            try: send_channel(f"⚔️ DUEL: `{o_srb}` vs `{srb}` — 7 days. Winner = most disciplined, NOT most profit. Good luck soldiers.")
            except: pass
            try: send_msg(opp, f"⚔️ Opponent found: `{srb}`. 7-day duel started! May the most disciplined win.")
            except: pass
            return send_msg(chat, f"⚔️ Opponent found: `{o_srb}`. Duel posted in HQ!")
        else:
            duel_queue.append(uid)
            return send_msg(chat, "⚔️ You are in duel queue. When second soldier joins, duel starts in HQ. Share bot link to find opponent faster.")
    if cmd in ("/guard",) or text == "🔒 Guard":
        states[uid] = {"step": "await_guard"}
        return send_msg(chat, "🔒 Guard: how many stops today? Reply number (0/1/2/3+). If 2+, I lock you till tomorrow 08:00.")
    if st.get("step") == "await_guard":
        states[uid] = {}
        t = text.strip()
        if t.startswith("2") or t.startswith("3") or "3+" in t:
            return send_msg(chat, "🔒 Locked till tomorrow 08:00. No trading soldier. Go walk. Prison avoids you this time.")
        return send_msg(chat, "Guard noted. Stay cold.")
    if cmd in ("/court",) or text == "⚖️ Court":
        states[uid] = {"step": "court1", "data": {}}
        return send_msg(chat, "⚖️ Friday Court — Q1/3: Where did you enter and where was your stop?")
    if st.get("step") == "court1" and len(text) > 2:
        st["data"]["q1"] = text[:500]; st["step"] = "court2"; states[uid] = st
        return send_msg(chat, "Q2/3: Where did you break the rule? (moved stop / revenge / overleverage / FOMO?)")
    if st.get("step") == "court2" and len(text) > 1:
        st["data"]["q2"] = text[:500]; st["step"] = "court3"; states[uid] = st
        return send_msg(chat, "Q3/3: What did you feel? (1 line, honest)")
    if st.get("step") == "court3" and len(text) > 1:
        d = st["data"]; d["q3"] = text[:500]
        full = f"Entry/stop: {d['q1']}\nBroke: {d['q2']}\nFeeling: {d['q3']}"
        cur = con.execute("INSERT INTO posts(user_id,kind,text) VALUES(?,?,?)", (uid, "court", full))
        con.commit(); pid = cur.lastrowid
        states[uid] = {}
        send_msg(chat, f"Received. Your case #{pid} as `{srb}` is in review. If approved it goes to HQ anonymously.")
        if ADMIN_ID:
            try: send_msg(ADMIN_ID, f"⚖️ New court #{pid} from `{srb}` ({uid}):\n{full[:1000]}\n\n/publish{pid} to post\n/reject{pid} to reject")
            except: pass
        return
    if cmd in ("/join",) or text == "🏴 Join HQ":
        return send_msg(chat, JOIN_TEXT)
    # payment claim
    tn = text.replace(" ", "")
    if len(text) > 20 and ("0x" in text or "TX" in text.upper() or "hash" in text.lower() or (tn.isalnum() and len(text) > 30)):
        send_msg(chat, "✅ Received! Checking payment. If valid you get invite within 12h.")
        print(f"PAY CLAIM {uid} {srb}: {text}")
        if ADMIN_ID and ADMIN_ID != uid:
            try: send_msg(ADMIN_ID, f"💰 Pay claim `{srb}` ({uid}):\n{text[:800]}\n\nTo approve:\n/approve {uid}")
            except: pass
        return
    # admin
    if ADMIN_ID and uid == ADMIN_ID:
        if cmd.startswith("/approve"):
            try:
                target = int(text.split()[1])
                con.execute("UPDATE users SET paid=1 WHERE user_id=?", (target,))
                con.commit()
                srow = con.execute("SELECT srb FROM users WHERE user_id=?", (target,)).fetchone()
                t_srb = srow[0] if srow else str(target)
                inv = api("createChatInviteLink", {"chat_id": CHANNEL_ID, "member_limit": 1, "name": t_srb})
                link = ""
                try: link = inv.get("result", {}).get("invite_link", "")
                except: pass
                msg = f"✅ Approved `{t_srb}`."
                if link: msg += f"\nInvite: {link}\nSend it to user {target}."
                else: msg += f"\n(No auto-link — create manually. Err: {str(inv)[:300]})"
                try:
                    if link: send_msg(target, f"✅ Payment confirmed! Welcome soldier `{t_srb}`.\nYour one-time HQ link:\n{link}\nRule: no signals, only discipline.")
                    else: send_msg(target, "✅ Payment confirmed! Wait for manual invite.")
                except: pass
                return send_msg(chat, msg)
            except Exception as e:
                return send_msg(chat, f"Usage: /approve 123456. Err {e}")
        if cmd.startswith("/publish"):
            try:
                pid = int(cmd.replace("/publish","").strip() or text.split()[1])
                row = con.execute("SELECT user_id,kind,text FROM posts WHERE id=?", (pid,)).fetchone()
                if not row: return send_msg(chat, "Not found.")
                puid, kind, ptxt = row
                prow = con.execute("SELECT srb FROM users WHERE user_id=?", (puid,)).fetchone()
                psrb = prow[0] if prow else str(puid)
                out = f"⚖️ COURT #{pid} from `{psrb}`:\n{ptxt}\n\nSoldiers vote: greed or fear?"
                send_channel(out)
                con.execute("UPDATE posts SET status='published' WHERE id=?", (pid,)); con.commit()
                try: send_msg(puid, f"Your case #{pid} published in HQ ✅")
                except: pass
                return send_msg(chat, f"Published #{pid}")
            except Exception as e:
                return send_msg(chat, f"Usage: /publish12  Err {e}")
        if cmd.startswith("/reject"):
            try:
                pid = int(cmd.replace("/reject","").strip() or text.split()[1])
                con.execute("UPDATE posts SET status='rejected' WHERE id=?", (pid,)); con.commit()
                return send_msg(chat, f"Rejected #{pid}")
            except Exception as e:
                return send_msg(chat, f"Usage: /reject12 Err {e}")
        if cmd == "/stats":
            tot = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            pd = con.execute("SELECT COUNT(*) FROM users WHERE paid=1").fetchone()[0]
            pen = con.execute("SELECT COUNT(*) FROM posts WHERE status='pending'").fetchone()[0]
            return send_msg(chat, f"📊 Users:{tot} Paid:{pd} Pending:{pen} Queue:{len(duel_queue)}")
        if cmd.startswith("/jail"):
            try:
                who = text.split()[1]
                send_channel(f"⛓️ PRISON: `{who}` — 24h for revenge trading. Shame + lesson. Others, don't repeat.")
                return send_msg(chat, f"Jailed {who}")
            except: return send_msg(chat, "Usage: /jail SRB-101")
        if cmd.startswith("/announce"):
            msg = text.replace("/announce","").strip()
            if msg: send_channel(msg); return send_msg(chat, "Announced.")
    return send_msg(chat, "Tap 👇\n🎯 Mission | ⚔️ Duel\n⚖️ Court | 🔒 Guard\n🏴 Join HQ | 📊 My Rank")

def keep_alive():
    port = int(os.getenv("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers()
            self.wfile.write(b"REKT BARRACKS alive")
        def log_message(self, *a): pass
    try: HTTPServer(("0.0.0.0", port), H).serve_forever()
    except Exception as e: print("keep_alive", e)

def main():
    threading.Thread(target=keep_alive, daemon=True).start()
    print("REKT BARRACKS running...")
    off = 0
    while True:
        try:
            j = api("getUpdates", {"offset": off, "timeout": 30})
            for up in j.get("result", []):
                off = up["update_id"] + 1
                msg = up.get("message") or {}
                chat = msg.get("chat", {}).get("id")
                uid = msg.get("from", {}).get("id")
                if not chat: continue
                txt = (msg.get("text") or msg.get("caption") or "").strip()
                if txt: handle(uid, chat, txt)
        except Exception as e:
            print("loop", e); time.sleep(3)

if __name__ == "__main__":
    main()
