from flask import Flask, render_template, request, jsonify, send_file
import sqlite3, csv, io, random
from pathlib import Path
from datetime import date, datetime, timedelta

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
DB = DATA / "beyond_emotions.db"

app = Flask(__name__)

MOODS = {
    1: ("Poor", "😞", "stormy"),
    2: ("Low", "🙁", "rainy"),
    3: ("Medium", "😐", "cloudy"),
    4: ("Good", "🙂", "sunny"),
    5: ("High", "🤩", "rainbow"),
}
EMOTIONS = ["Happy", "Sad", "Angry", "Anxious", "Calm", "Excited", "Tired", "Grateful", "Lonely", "Hopeful"]
QUOTES = [
    "You do not have to bloom every day. Rest is part of growing.",
    "Small steps still move you forward.",
    "A difficult day is not a difficult life.",
    "You are allowed to begin again, as many times as you need.",
    "Progress can be quiet. Keep going.",
    "Be proud of how you keep showing up.",
    "Your feelings deserve kindness, not judgement.",
]
SUGGESTIONS = {
    "Sad": ["Listen to a comforting song", "Write one thing you wish someone understood", "Step outside for a little fresh air"],
    "Angry": ["Pause and take five slow breaths", "Move away from the trigger for a moment", "Try writing what you need without sending it"],
    "Anxious": ["Try the 4–4–6 breathing exercise", "Name five things you can see", "Break your next task into one tiny step"],
    "Tired": ["Take a screen break", "Drink some water", "Give yourself permission to rest"],
    "Lonely": ["Send a simple hello to someone you trust", "Spend a few minutes somewhere you feel comfortable", "Write a kind note to yourself"],
    "Happy": ["Save this moment in your journal", "Share your good news with someone", "Celebrate a little win"],
    "Calm": ["Notice what helped you feel calm", "Keep a little space for yourself", "Capture this moment in your journal"],
    "Excited": ["Write down what you are looking forward to", "Turn the excitement into one small action", "Celebrate your enthusiasm"],
    "Grateful": ["Write three things you appreciate", "Tell someone thank you", "Save this moment"],
    "Hopeful": ["Write one goal for tomorrow", "Take one small step toward it", "Remember what gives you hope"],
}
MUSIC = {
    "Sad": "Soft piano / gentle acoustic",
    "Angry": "Calm instrumental / slow ambient",
    "Anxious": "Nature sounds / slow lo-fi",
    "Tired": "Quiet ambient / restful sounds",
    "Lonely": "Warm acoustic / familiar favourites",
    "Happy": "Feel-good pop / upbeat favourites",
    "Calm": "Ambient / instrumental",
    "Excited": "Upbeat indie / energetic playlists",
    "Grateful": "Warm acoustic / peaceful instrumental",
    "Hopeful": "Uplifting instrumental / gentle pop",
}

def connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date TEXT NOT NULL,
            created_at TEXT NOT NULL,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            emotion TEXT NOT NULL,
            note TEXT DEFAULT '',
            helpful_action TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            entry_date TEXT NOT NULL,
            title TEXT DEFAULT '',
            body TEXT NOT NULL,
            gratitude TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS wins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            entry_date TEXT NOT NULL,
            description TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS garden_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            action TEXT NOT NULL
        );
        """)

def rows_to_dict(rows):
    return [dict(r) for r in rows]

@app.route("/")
def home():
    return render_template("index.html")

@app.get("/api/dashboard")
def dashboard():
    with connect() as con:
        checkins = rows_to_dict(con.execute("SELECT * FROM checkins ORDER BY entry_date DESC, id DESC LIMIT 90").fetchall())
        journals = con.execute("SELECT COUNT(*) n FROM journal").fetchone()["n"]
        wins = con.execute("SELECT COUNT(*) n FROM wins").fetchone()["n"]
        garden = con.execute("SELECT COUNT(*) n FROM garden_actions").fetchone()["n"]
    checkins.reverse()
    recent = checkins[-7:]
    avg = round(sum(x["rating"] for x in recent)/len(recent), 1) if recent else None
    counts = {}
    for x in checkins:
        counts[x["emotion"]] = counts.get(x["emotion"], 0) + 1
    top = max(counts, key=counts.get) if counts else "Not enough data yet"
    today = date.today().isoformat()
    today_entry = next((x for x in reversed(checkins) if x["entry_date"] == today), None)
    return jsonify({
        "checkins": checkins, "recent": recent, "average": avg, "top_emotion": top,
        "journals": journals, "wins": wins, "garden": garden, "today_entry": today_entry,
        "quote": random.choice(QUOTES), "mood_labels": {str(k): v[0] for k,v in MOODS.items()}
    })

@app.post("/api/checkin")
def checkin():
    data = request.get_json(force=True)
    try:
        rating = int(data.get("rating", 3))
    except (TypeError, ValueError):
        return jsonify(error="Choose a mood level from 1 to 5."), 400
    if rating not in MOODS:
        return jsonify(error="Mood rating must be between 1 and 5."), 400
    emotion = str(data.get("emotion", "Calm")).strip()
    if emotion not in EMOTIONS:
        return jsonify(error="Choose an emotion from the list."), 400
    note = str(data.get("note", ""))[:1200]
    helpful = str(data.get("helpful_action", ""))[:250]
    today = date.today().isoformat()
    now = datetime.now().isoformat(timespec="seconds")
    with connect() as con:
        con.execute("INSERT INTO checkins(entry_date,created_at,rating,emotion,note,helpful_action) VALUES(?,?,?,?,?,?)",
                    (today, now, rating, emotion, note, helpful))
        con.execute("INSERT INTO garden_actions(created_at,action) VALUES(?,?)", (now, "checkin"))
    return jsonify(ok=True, message="Your check-in has been saved. Your garden grew a little!")

@app.post("/api/journal")
def journal():
    d = request.get_json(force=True)
    body = str(d.get("body", "")).strip()[:5000]
    if not body:
        return jsonify(error="Write a few words before saving."), 400
    with connect() as con:
        con.execute("INSERT INTO journal(created_at,entry_date,title,body,gratitude) VALUES(?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), date.today().isoformat(),
                     str(d.get("title","A little note"))[:100], body, str(d.get("gratitude",""))[:500]))
        con.execute("INSERT INTO garden_actions(created_at,action) VALUES(?,?)",
                    (datetime.now().isoformat(timespec="seconds"), "journal"))
    return jsonify(ok=True, message="Your memory has been saved.")

@app.get("/api/journal")
def get_journal():
    with connect() as con:
        items = rows_to_dict(con.execute("SELECT * FROM journal ORDER BY id DESC LIMIT 30").fetchall())
    return jsonify(items)

@app.post("/api/win")
def add_win():
    d = request.get_json(force=True)
    desc = str(d.get("description","")).strip()[:300]
    if not desc:
        return jsonify(error="Add your little win first."), 400
    with connect() as con:
        con.execute("INSERT INTO wins(created_at,entry_date,description) VALUES(?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), date.today().isoformat(), desc))
        con.execute("INSERT INTO garden_actions(created_at,action) VALUES(?,?)",
                    (datetime.now().isoformat(timespec="seconds"), "win"))
    return jsonify(ok=True, message="Little win saved. That counts!")

@app.get("/api/wins")
def get_wins():
    with connect() as con:
        return jsonify(rows_to_dict(con.execute("SELECT * FROM wins ORDER BY id DESC LIMIT 30").fetchall()))

@app.get("/api/comfort/<emotion>")
def comfort(emotion):
    if emotion not in SUGGESTIONS:
        emotion = "Calm"
    return jsonify(emotion=emotion, quote=random.choice(QUOTES),
                   suggestions=random.sample(SUGGESTIONS[emotion], k=min(2,len(SUGGESTIONS[emotion]))),
                   music=MUSIC[emotion])

@app.get("/api/export")
def export_csv():
    with connect() as con:
        data = rows_to_dict(con.execute("SELECT entry_date,rating,emotion,note,helpful_action FROM checkins ORDER BY entry_date").fetchall())
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["entry_date","rating","emotion","note","helpful_action"])
    writer.writeheader()
    writer.writerows(data)
    mem = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    mem.seek(0)
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name="dailymoodai_mood_history.csv")

@app.get("/api/health")
def health():
    return jsonify(status="ok", database="connected", app="DailyMood AI – Beyond Emotions")

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
