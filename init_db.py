import sqlite3

conn = sqlite3.connect("database.db")
c = conn.cursor()

# Table aliments
c.execute("""
CREATE TABLE IF NOT EXISTS food (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    calories REAL,
    protein REAL,
    carbs REAL,
    fats REAL
)
""")

# Table repas
c.execute("""
CREATE TABLE IF NOT EXISTS meals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    food_id INTEGER,
    quantity REAL,
    date TEXT DEFAULT CURRENT_TIMESTAMP
);

""")

# Table profil corporel
c.execute("""
CREATE TABLE IF NOT EXISTS body_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    weight REAL,
    height REAL,
    age INTEGER,
    fat REAL,
    muscle REAL,
    bone REAL,
    date TEXT DEFAULT CURRENT_TIMESTAMP
)
""")

# Table exercices
c.execute("""
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    calories_burn REAL
)
""")

# Table séances
c.execute("""
CREATE TABLE IF NOT EXISTS workouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id INTEGER,
    reps INTEGER,
    sets INTEGER,
    date TEXT DEFAULT CURRENT_TIMESTAMP
)
""")

conn.commit()
conn.close()

print("Base de données créée ✅")
