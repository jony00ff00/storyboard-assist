"""Storage: one SQLite file for storyboards, decisions, shares, style uploads,
feedback and the token change log, plus the app's working token file.

The working token file starts as a copy of tokens/design-tokens.json from the
repo. Confirmed tokens are written there; 'Export tokens' on the style page
gives a file to commit back to the repo.
"""
import json
import secrets
import shutil
import sqlite3
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_TOKENS = ROOT / "tokens" / "design-tokens.json"

SCHEMA = """
create table if not exists storyboards(
  id text primary key, created real, title text, source text, input json, result json);
create table if not exists decisions(
  storyboard text, key text, state text, note text, updated real, primary key(storyboard, key));
create table if not exists shares(token text primary key, storyboard text, created real);
create table if not exists uploads(
  id text primary key, created real, kind text, name text, mime text, file text,
  tags json, extract json, outlier integer default 0);
create table if not exists feedback(
  id integer primary key autoincrement, created real, storyboard text, visual text,
  vtype text, token text, comment text, status text default 'open');
create table if not exists queue_state(key text primary key, status text, value text, updated real);
create table if not exists captures(
  id text primary key, created real, url text, method text, status text, error text, dir text, draft json, record_id text);
create table if not exists events(
  id integer primary key autoincrement, created real, storyboard text, key text, state text, note text, context json);
create table if not exists developed(
  storyboard text, key text, work json, updated real, primary key(storyboard, key));
create table if not exists rechecks(change_id text, record text, done integer default 0, primary key(change_id, record));
create table if not exists token_log(
  id integer primary key autoincrement, created real, token text, old json, new json, status text, source text);
"""


class Store:
    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "uploads").mkdir(exist_ok=True)
        self.tokens_path = self.dir / "design-tokens.json"
        if not self.tokens_path.exists():
            shutil.copy(REPO_TOKENS, self.tokens_path)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.dir / "app.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    # -------------------------------------------------------------- helpers
    def q(self, sql, args=()):
        with self.lock:
            cur = self.db.execute(sql, args)
            rows = cur.fetchall()
            self.db.commit()
            return [dict(r) for r in rows]

    @staticmethod
    def new_id(prefix=""):
        return prefix + secrets.token_hex(5)

    # -------------------------------------------------------------- storyboards
    def add_storyboard(self, title, source, inp, result):
        sid = self.new_id("sb")
        self.q("insert into storyboards values(?,?,?,?,?,?)", (sid, time.time(), title, source, json.dumps(inp), json.dumps(result)))
        return sid

    def update_result(self, sid, result):
        self.q("update storyboards set result=? where id=?", (json.dumps(result), sid))

    def storyboard(self, sid):
        r = self.q("select * from storyboards where id=?", (sid,))
        if not r:
            return None
        r = r[0]
        r["input"] = json.loads(r["input"])
        r["result"] = json.loads(r["result"])
        return r

    def storyboards(self):
        return self.q("select id, created, title, source from storyboards order by created desc")

    def delete_storyboard(self, sid):
        for t, col in (("storyboards", "id"), ("decisions", "storyboard"), ("shares", "storyboard"), ("developed", "storyboard")):
            self.q(f"delete from {t} where {col}=?", (sid,))

    def decisions(self, sid):
        return {r["key"]: {"state": r["state"], "note": r["note"]} for r in self.q("select * from decisions where storyboard=?", (sid,))}

    def decide(self, sid, key, state, note=""):
        if state == "open":
            self.q("delete from decisions where storyboard=? and key=?", (sid, key))
        else:
            self.q("insert or replace into decisions values(?,?,?,?,?)", (sid, key, state, note or "", time.time()))

    def developed(self, sid):
        """What has been made of each visual the writer developed, by decision key and option."""
        return {r["key"]: json.loads(r["work"]) for r in self.q("select key, work from developed where storyboard=?", (sid,))}

    def save_developed(self, sid, key, work):
        self.q("insert or replace into developed values(?,?,?,?)", (sid, key, json.dumps(work), time.time()))

    def drop_developed(self, sid, key):
        self.q("delete from developed where storyboard=? and key=?", (sid, key))

    def log_event(self, sid, key, state, note, context):
        self.q("insert into events(created, storyboard, key, state, note, context) values(?,?,?,?,?,?)", (time.time(), sid, key, state, note or "", json.dumps(context)))

    def events(self):
        rows = self.q("select * from events order by id")
        for r in rows:
            r["context"] = json.loads(r["context"] or "{}")
        return rows

    def all_decisions(self):
        return self.q("select * from decisions")

    # -------------------------------------------------------------- captures (library growth)
    def add_capture(self, url, method, cap_dir):
        cid = self.new_id("cap")
        self.q("insert into captures values(?,?,?,?,?,?,?,?,?)", (cid, time.time(), url, method, "running", None, str(cap_dir), None, None))
        return cid

    def update_capture(self, cid, **kw):
        for k, v in kw.items():
            if k == "draft":
                v = json.dumps(v)
            self.q(f"update captures set {k}=? where id=?", (v, cid))

    def capture(self, cid):
        r = self.q("select * from captures where id=?", (cid,))
        if not r:
            return None
        r = r[0]
        r["draft"] = json.loads(r["draft"]) if r["draft"] else None
        return r

    def captures(self):
        return self.q("select id, created, url, method, status, error, record_id from captures order by created desc")

    def rechecks(self):
        return self.q("select * from rechecks")

    def add_rechecks(self, change_id, records):
        for r in records:
            self.q("insert or ignore into rechecks values(?,?,0)", (change_id, r))

    def set_recheck(self, change_id, record, done):
        self.q("update rechecks set done=? where change_id=? and record=?", (1 if done else 0, change_id, record))

    def share(self, sid):
        r = self.q("select token from shares where storyboard=?", (sid,))
        if r:
            return r[0]["token"]
        tok = secrets.token_urlsafe(9)
        self.q("insert into shares values(?,?,?)", (tok, sid, time.time()))
        return tok

    def shared(self, token):
        r = self.q("select storyboard from shares where token=?", (token,))
        return r[0]["storyboard"] if r else None

    # -------------------------------------------------------------- tokens
    def tokens(self):
        return json.loads(self.tokens_path.read_text(encoding="utf-8"))

    def save_tokens(self, tokens):
        tmp = self.tokens_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tokens, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.tokens_path)

    def log_token(self, token, old, new, status, source):
        self.q("insert into token_log(created, token, old, new, status, source) values(?,?,?,?,?,?)", (time.time(), token, json.dumps(old), json.dumps(new), status, source))

    def token_log(self, limit=200):
        rows = self.q("select * from token_log order by id desc limit ?", (limit,))
        for r in rows:
            r["old"], r["new"] = json.loads(r["old"]), json.loads(r["new"])
        return rows

    # -------------------------------------------------------------- uploads
    def add_upload(self, kind, name, mime, file, tags, extract):
        uid = self.new_id("up")
        self.q("insert into uploads values(?,?,?,?,?,?,?,?,0)", (uid, time.time(), kind, name, mime, file, json.dumps(tags), json.dumps(extract)))
        return uid

    def uploads(self):
        rows = self.q("select * from uploads order by created")
        for r in rows:
            r["tags"], r["extract"] = json.loads(r["tags"]), json.loads(r["extract"])
        return rows

    def set_outlier(self, uid, flag):
        self.q("update uploads set outlier=? where id=?", (1 if flag else 0, uid))

    def delete_upload(self, uid):
        r = self.q("select file from uploads where id=?", (uid,))
        if r and r[0]["file"]:
            p = self.dir / "uploads" / r[0]["file"]
            if p.exists():
                p.unlink()
        self.q("delete from uploads where id=?", (uid,))

    # -------------------------------------------------------------- feedback and queue
    def add_feedback(self, sid, visual, vtype, token, comment):
        self.q("insert into feedback(created, storyboard, visual, vtype, token, comment) values(?,?,?,?,?,?)", (time.time(), sid, visual, vtype, token, comment))

    def feedback(self):
        return self.q("select * from feedback order by id desc")

    def queue_state(self):
        return {r["key"]: r for r in self.q("select * from queue_state")}

    def set_queue_state(self, key, status, value=None):
        self.q("insert or replace into queue_state values(?,?,?,?)", (key, status, json.dumps(value), time.time()))
