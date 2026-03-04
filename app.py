from flask import Flask, render_template, request, redirect
import sqlite3

app = Flask(__name__)

# --- Connexion à la DB avec row_factory pour accéder par nom ---
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

# --- Initialisation DB et données de test ---
def init_db():
    db = get_db()
    db.execute("""
        CREATE TABLE IF NOT EXISTS food (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            calories REAL,
            protein REAL,
            carbs REAL,
            fats REAL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS meals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_id INTEGER,
            quantity REAL,
            date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute("""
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
    db.execute("""
        CREATE TABLE IF NOT EXISTS exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            calories_burn REAL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exercise_id INTEGER,
            reps INTEGER,
            sets INTEGER,
            date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # --- Ajout aliments de test si table vide ---
    if not db.execute("SELECT * FROM food").fetchone():
        db.executemany(
            "INSERT INTO food (name, calories, protein, carbs, fats) VALUES (?,?,?,?,?)",
            [
                ("Pomme", 52, 0.3, 14, 0.2),
                ("Banane", 89, 1.1, 23, 0.3),
                ("Oeuf", 155, 13, 1.1, 11),
                ("Poulet", 165, 31, 0, 3.6)
            ]
        )

    # --- Ajout exercices de test ---
    if not db.execute("SELECT * FROM exercises").fetchone():
        db.executemany(
            "INSERT INTO exercises (name, calories_burn) VALUES (?,?)",
            [
                ("Course", 10),
                ("Velo", 8)
            ]
        )

    db.commit()
    db.close()

init_db()

# --- PAGE ACCUEIL ---
@app.route("/")
def index():
    return render_template("index.html")

# --- PAGE FOOD ---
@app.route("/food", methods=["GET","POST"])
def food():
    db = get_db()
    if request.method == "POST":
        db.execute(
            "INSERT INTO food (name, calories, protein, carbs, fats) VALUES (?,?,?,?,?)",
            (
                request.form["name"],
                float(request.form["calories"]),
                float(request.form["protein"]),
                float(request.form["carbs"]),
                float(request.form["fats"])
            )
        )
        db.commit()
        return redirect("/food")

    foods = db.execute("SELECT * FROM food").fetchall()
    return render_template("food.html", foods=foods)

# --- PAGE MEALS ---

@app.route("/meals", methods=["GET", "POST"])
def meals():
    db = get_db()
    foods = db.execute("SELECT * FROM food").fetchall()

    # --- Ajouter un repas ---
    if request.method == "POST":
        food_id = int(request.form["food_id"])
        quantity = float(request.form["quantity"])  # en grammes

        db.execute("INSERT INTO meals (food_id, quantity) VALUES (?, ?)", (food_id, quantity))
        db.commit()
        return redirect("/meals")

    # --- Repas du jour ---
    meals_today = db.execute("""
        SELECT m.quantity, f.name, f.calories, f.protein, f.carbs, f.fats
        FROM meals m
        JOIN food f ON m.food_id = f.id
        WHERE date(m.date) = date('now')
    """).fetchall()

    # --- Calcul des totaux ---
    total_cal = total_protein = total_carbs = total_fats = 0
    for m in meals_today:
        q = m["quantity"]
        total_cal += m["calories"] * q / 100
        total_protein += m["protein"] * q / 100
        total_carbs += m["carbs"] * q / 100
        total_fats += m["fats"] * q / 100

    return render_template("meals.html",
                           foods=foods,
                           meals_today=meals_today,
                           total_cal=round(total_cal, 2),
                           total_protein=round(total_protein, 2),
                           total_carbs=round(total_carbs, 2),
                           total_fats=round(total_fats, 2))

# --- Nouvelle route pour réinitialiser les repas du jour ---
@app.route("/meals/reset", methods=["POST"])
def reset_meals():
    db = get_db()
    db.execute("DELETE FROM meals WHERE date(date) = date('now')")
    db.commit()
    return redirect("/meals")


# --- PAGE PROFILE ---
@app.route("/profile", methods=["GET","POST"])
def profile():
    db = get_db()
    data = {}

    last = db.execute("""
        SELECT weight, height, age, fat, muscle
        FROM body_stats
        ORDER BY id DESC
        LIMIT 1
    """).fetchone()

    if last:
        data["weight"] = last["weight"]
        data["height"] = last["height"]
        data["age"] = last["age"]
        data["fat"] = last["fat"]
        data["muscle"] = last["muscle"]

        kg_fat = round(last["weight"] * last["fat"] / 100, 2)
        kg_muscle = round(last["weight"] * last["muscle"] / 100, 2)

        bmr = 10 * last["weight"] + 6.25 * last["height"] - 5 * last["age"] + 5
        tdee = bmr * 1.55 + 450  # 5j musculation + cardio
        calories = round(tdee - 300)

        protein = round(last["weight"] * 2.2)
        fats = round(last["weight"] * 0.8)
        carbs = round((calories - (protein*4 + fats*9)) / 4)

        data.update({
            "kg_fat": kg_fat,
            "kg_muscle": kg_muscle,
            "calories": calories,
            "protein": protein,
            "carbs": carbs,
            "fats": fats
        })

    if request.method == "POST":
        weight = float(request.form["weight"])
        height = float(request.form["height"])
        age = int(request.form["age"])
        fat = float(request.form["fat"])
        muscle = float(request.form["muscle"])

        db.execute("""
            INSERT INTO body_stats (weight, height, age, fat, muscle)
            VALUES (?,?,?,?,?)
        """, (weight, height, age, fat, muscle))
        db.commit()
        return redirect("/profile")

    return render_template("profile.html", **data)

# --- PAGE TRAINING ---
@app.route("/training", methods=["GET","POST"])
def training():
    db = get_db()
    exercises = db.execute("SELECT * FROM exercises").fetchall()
    calories = None

    if request.method == "POST":
        ex_id = int(request.form["exercise_id"])
        duration = float(request.form["duration"])
        ex = db.execute("SELECT * FROM exercises WHERE id=?", (ex_id,)).fetchone()
        calories = round(ex["calories_burn"] * duration,2)

    return render_template("training.html", exercises=exercises, calories=calories)

if __name__ == "__main__":
    app.run(debug=True)
