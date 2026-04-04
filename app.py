from flask import Flask, render_template, request, redirect, jsonify
from datetime import datetime, date, timedelta
import sqlite3

app = Flask(__name__)


def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS food (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            calories REAL,
            protein REAL,
            carbs REAL,
            fats REAL,
            fiber REAL DEFAULT 0
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS meals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_id INTEGER,
            quantity REAL,
            meal_type TEXT DEFAULT 'other',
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
            bone REAL DEFAULT 0,
            gender TEXT DEFAULT 'male',
            goal TEXT DEFAULT 'maintain',
            date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            calories_burn REAL,
            category TEXT DEFAULT 'cardio'
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exercise_id INTEGER,
            reps INTEGER DEFAULT 0,
            sets INTEGER DEFAULT 1,
            reps_actual INTEGER DEFAULT 0,
            weight_used REAL DEFAULT 0,
            notes TEXT DEFAULT '',
            date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS water (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL,
            date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Safe migrations for existing databases
    migrations = [
        "ALTER TABLE food ADD COLUMN fiber REAL DEFAULT 0",
        "ALTER TABLE meals ADD COLUMN meal_type TEXT DEFAULT 'other'",
        "ALTER TABLE body_stats ADD COLUMN gender TEXT DEFAULT 'male'",
        "ALTER TABLE body_stats ADD COLUMN goal TEXT DEFAULT 'maintain'",
        "ALTER TABLE body_stats ADD COLUMN bone REAL DEFAULT 0",
        "ALTER TABLE exercises ADD COLUMN category TEXT DEFAULT 'cardio'",
        "ALTER TABLE workouts ADD COLUMN reps_actual INTEGER DEFAULT 0",
        "ALTER TABLE workouts ADD COLUMN weight_used REAL DEFAULT 0",
        "ALTER TABLE workouts ADD COLUMN notes TEXT DEFAULT ''",
    ]
    for sql in migrations:
        try:
            db.execute(sql)
        except Exception:
            pass

    if not db.execute("SELECT * FROM exercises").fetchone():
        db.executemany(
            "INSERT INTO exercises (name, calories_burn, category) VALUES (?,?,?)",
            [
                ("Course", 10, "cardio"),
                ("Vélo", 8, "cardio"),
                ("Musculation", 6, "musculation"),
                ("Natation", 9, "cardio"),
                ("HIIT", 12, "cardio"),
                ("Football", 8, "sport"),
                ("Corde à sauter", 11, "cardio"),
                ("Yoga", 3, "flexibilité"),
            ]
        )
    else:
        # Ensure default exercises exist
        existing = {r['name'] for r in db.execute("SELECT name FROM exercises").fetchall()}
        defaults = [
            ("Musculation",   6,  "musculation"),
            ("Natation",      9,  "cardio"),
            ("HIIT",          12, "cardio"),
            ("Football",      8,  "sport"),
            ("Corde à sauter",11, "cardio"),
            ("Yoga",          3,  "flexibilité"),
        ]
        for name, cal, cat in defaults:
            if name not in existing:
                db.execute("INSERT INTO exercises (name, calories_burn, category) VALUES (?,?,?)",
                           (name, cal, cat))
        # Fix NULL categories
        db.execute("UPDATE exercises SET category='musculation' WHERE category IS NULL AND name IN ('Musculation','musculation')")
        db.execute("UPDATE exercises SET category='cardio' WHERE category IS NULL")

    db.commit()
    db.close()


init_db()


def compute_targets(last):
    if not last:
        return {}
    try:
        gender = last['gender'] or 'male'
    except Exception:
        gender = 'male'
    try:
        goal = last['goal'] or 'maintain'
    except Exception:
        goal = 'maintain'

    if gender == 'female':
        bmr = 10 * last['weight'] + 6.25 * last['height'] - 5 * last['age'] - 161
    else:
        bmr = 10 * last['weight'] + 6.25 * last['height'] - 5 * last['age'] + 5

    tdee = bmr * 1.55

    if goal == 'bulk':
        calories = round(tdee + 300)
    elif goal == 'cut':
        calories = round(tdee - 400)
    else:
        calories = round(tdee)

    protein = round(last['weight'] * 2.2)
    fats = round(last['weight'] * 0.8)
    carbs = round((calories - (protein * 4 + fats * 9)) / 4)
    carbs = max(50, carbs)
    bmi = round(last['weight'] / ((last['height'] / 100) ** 2), 1)

    return {
        "calories": calories, "protein": protein,
        "carbs": carbs, "fats": fats, "bmi": bmi,
        "tdee": round(tdee), "bmr": round(bmr), "goal": goal
    }


def safe_pct(value, target):
    if not target or target == 0:
        return 0
    return min(100, int(value * 100 / target))


def get_streak():
    db = get_db()
    rows = db.execute("""
        SELECT DISTINCT date(date) as day FROM meals
        ORDER BY day DESC LIMIT 60
    """).fetchall()
    db.close()

    if not rows:
        return 0

    streak = 0
    today = date.today()
    expected = today

    for row in rows:
        row_date = date.fromisoformat(row['day'])
        if row_date == expected:
            streak += 1
            expected -= timedelta(days=1)
        elif row_date == today - timedelta(days=1) and streak == 0:
            # Start counting from yesterday if nothing today
            streak += 1
            expected = row_date - timedelta(days=1)
        else:
            break

    return streak


# ── DASHBOARD ──────────────────────────────────────────────────
@app.route("/")
def index():
    db = get_db()

    meals_today = db.execute("""
        SELECT m.quantity, m.meal_type, f.calories, f.protein, f.carbs, f.fats, f.fiber
        FROM meals m JOIN food f ON m.food_id = f.id
        WHERE date(m.date) = date('now')
    """).fetchall()

    total_cal     = round(sum(m['calories'] * m['quantity'] / 100 for m in meals_today))
    total_protein = round(sum(m['protein']  * m['quantity'] / 100 for m in meals_today))
    total_carbs   = round(sum(m['carbs']    * m['quantity'] / 100 for m in meals_today))
    total_fats    = round(sum(m['fats']     * m['quantity'] / 100 for m in meals_today))
    total_fiber   = round(sum((m['fiber'] or 0) * m['quantity'] / 100 for m in meals_today), 1)

    workouts_today = db.execute("""
        SELECT e.name, e.calories_burn, w.reps as duration, e.category
        FROM workouts w JOIN exercises e ON w.exercise_id = e.id
        WHERE date(w.date) = date('now')
    """).fetchall()
    total_burned = round(sum(w['calories_burn'] * w['duration'] for w in workouts_today))

    water_today = db.execute("""
        SELECT COALESCE(SUM(amount), 0) as total
        FROM water WHERE date(date) = date('now')
    """).fetchone()['total']

    last = db.execute("SELECT * FROM body_stats ORDER BY id DESC LIMIT 1").fetchone()
    targets = compute_targets(last)

    water_goal = 2500
    water_pct  = safe_pct(water_today, water_goal)
    net_cal    = total_cal - total_burned
    streak     = get_streak()

    # Last 7 days calories for chart
    weekly = db.execute("""
        SELECT date(m.date) as day,
               ROUND(SUM(f.calories * m.quantity / 100), 0) as total_cal
        FROM meals m JOIN food f ON m.food_id = f.id
        GROUP BY date(m.date)
        ORDER BY day DESC LIMIT 7
    """).fetchall()
    weekly_labels   = [r['day'] for r in reversed(weekly)]
    weekly_calories = [int(r['total_cal']) for r in reversed(weekly)]

    db.close()

    return render_template("index.html",
        today=datetime.now().strftime("%A %d %B %Y"),
        total_cal=total_cal, total_protein=total_protein,
        total_carbs=total_carbs, total_fats=total_fats, total_fiber=total_fiber,
        target_cal=targets.get('calories', 0),
        target_protein=targets.get('protein', 0),
        target_carbs=targets.get('carbs', 0),
        target_fats=targets.get('fats', 0),
        cal_pct=safe_pct(total_cal, targets.get('calories', 0)),
        protein_pct=safe_pct(total_protein, targets.get('protein', 0)),
        carbs_pct=safe_pct(total_carbs, targets.get('carbs', 0)),
        fats_pct=safe_pct(total_fats, targets.get('fats', 0)),
        total_burned=total_burned,
        net_cal=net_cal,
        workouts_today=workouts_today,
        has_profile=bool(last),
        water_today=round(water_today),
        water_goal=water_goal,
        water_pct=water_pct,
        streak=streak,
        weekly_labels=weekly_labels,
        weekly_calories=weekly_calories,
        goal=targets.get('goal', 'maintain')
    )


@app.route("/water/add", methods=["POST"])
def add_water():
    amount = float(request.form.get("amount", 250))
    db = get_db()
    db.execute("INSERT INTO water (amount) VALUES (?)", (amount,))
    db.commit()
    db.close()
    return redirect("/")


@app.route("/water/reset", methods=["POST"])
def reset_water():
    db = get_db()
    db.execute("DELETE FROM water WHERE date(date) = date('now')")
    db.commit()
    db.close()
    return redirect("/")


# ── FOOD ───────────────────────────────────────────────────────
@app.route("/food", methods=["GET", "POST"])
def food():
    db = get_db()
    if request.method == "POST":
        db.execute(
            "INSERT INTO food (name, calories, protein, carbs, fats, fiber) VALUES (?,?,?,?,?,?)",
            (
                request.form["name"].strip(),
                float(request.form["calories"]),
                float(request.form["protein"]),
                float(request.form["carbs"]),
                float(request.form["fats"]),
                float(request.form.get("fiber", 0) or 0),
            )
        )
        db.commit()
        db.close()
        return redirect("/food")
    foods = db.execute("SELECT * FROM food ORDER BY name").fetchall()
    db.close()
    return render_template("food.html", foods=foods)


@app.route("/food/delete/<int:food_id>", methods=["POST"])
def delete_food(food_id):
    db = get_db()
    db.execute("DELETE FROM food WHERE id=?", (food_id,))
    db.commit()
    db.close()
    return redirect("/food")


@app.route("/food/edit/<int:food_id>", methods=["POST"])
def edit_food(food_id):
    db = get_db()
    db.execute("""
        UPDATE food SET name=?, calories=?, protein=?, carbs=?, fats=?, fiber=?
        WHERE id=?
    """, (
        request.form["name"].strip(),
        float(request.form["calories"]),
        float(request.form["protein"]),
        float(request.form["carbs"]),
        float(request.form["fats"]),
        float(request.form.get("fiber", 0) or 0),
        food_id
    ))
    db.commit()
    db.close()
    return redirect("/food")


# ── MEALS ──────────────────────────────────────────────────────
@app.route("/meals", methods=["GET", "POST"])
def meals():
    db = get_db()
    foods = db.execute("SELECT * FROM food ORDER BY name").fetchall()
    selected_date = request.args.get("date", date.today().isoformat())

    if request.method == "POST":
        food_id   = int(request.form["food_id"])
        quantity  = float(request.form["quantity"])
        meal_type = request.form.get("meal_type", "other")
        db.execute(
            "INSERT INTO meals (food_id, quantity, meal_type) VALUES (?,?,?)",
            (food_id, quantity, meal_type)
        )
        db.commit()
        db.close()
        return redirect(f"/meals?date={selected_date}")

    meals_today = db.execute("""
        SELECT m.id, m.quantity, m.meal_type, f.name,
               f.calories, f.protein, f.carbs, f.fats, f.fiber
        FROM meals m JOIN food f ON m.food_id = f.id
        WHERE date(m.date) = ?
        ORDER BY m.meal_type, m.id
    """, (selected_date,)).fetchall()

    total_cal = total_protein = total_carbs = total_fats = total_fiber = 0
    for m in meals_today:
        q = m["quantity"]
        total_cal     += m["calories"] * q / 100
        total_protein += m["protein"]  * q / 100
        total_carbs   += m["carbs"]    * q / 100
        total_fats    += m["fats"]     * q / 100
        total_fiber   += (m["fiber"] or 0) * q / 100

    last = db.execute("SELECT * FROM body_stats ORDER BY id DESC LIMIT 1").fetchone()
    targets = compute_targets(last)

    # Group by meal type
    meal_groups = {}
    for m in meals_today:
        mt = m['meal_type'] or 'other'
        meal_groups.setdefault(mt, []).append(m)

    db.close()

    return render_template("meals.html",
        foods=foods,
        meals_today=meals_today,
        meal_groups=meal_groups,
        selected_date=selected_date,
        total_cal=round(total_cal, 1),
        total_protein=round(total_protein, 1),
        total_carbs=round(total_carbs, 1),
        total_fats=round(total_fats, 1),
        total_fiber=round(total_fiber, 1),
        target_cal=targets.get('calories', 0),
        target_protein=targets.get('protein', 0),
        target_carbs=targets.get('carbs', 0),
        target_fats=targets.get('fats', 0),
        cal_pct=safe_pct(total_cal, targets.get('calories', 0)),
        protein_pct=safe_pct(total_protein, targets.get('protein', 0)),
        carbs_pct=safe_pct(total_carbs, targets.get('carbs', 0)),
        fats_pct=safe_pct(total_fats, targets.get('fats', 0))
    )


@app.route("/meals/delete/<int:meal_id>", methods=["POST"])
def delete_meal(meal_id):
    db = get_db()
    meal = db.execute("SELECT date(date) as day FROM meals WHERE id=?", (meal_id,)).fetchone()
    day  = meal['day'] if meal else date.today().isoformat()
    db.execute("DELETE FROM meals WHERE id=?", (meal_id,))
    db.commit()
    db.close()
    return redirect(f"/meals?date={day}")


@app.route("/meals/reset", methods=["POST"])
def reset_meals():
    selected_date = request.form.get("date", date.today().isoformat())
    db = get_db()
    db.execute("DELETE FROM meals WHERE date(date) = ?", (selected_date,))
    db.commit()
    db.close()
    return redirect(f"/meals?date={selected_date}")


# ── PROFILE ────────────────────────────────────────────────────
@app.route("/profile", methods=["GET", "POST"])
def profile():
    db = get_db()
    data = {}

    if request.method == "POST":
        db.execute("""
            INSERT INTO body_stats (weight, height, age, fat, muscle, gender, goal)
            VALUES (?,?,?,?,?,?,?)
        """, (
            float(request.form["weight"]),
            float(request.form["height"]),
            int(request.form["age"]),
            float(request.form["fat"]),
            float(request.form["muscle"]),
            request.form.get("gender", "male"),
            request.form.get("goal", "maintain"),
        ))
        db.commit()
        db.close()
        return redirect("/profile")

    last = db.execute("SELECT * FROM body_stats ORDER BY id DESC LIMIT 1").fetchone()

    if last:
        data["weight"] = last["weight"]
        data["height"] = last["height"]
        data["age"]    = last["age"]
        data["fat"]    = last["fat"]
        data["muscle"] = last["muscle"]
        data["gender"] = last["gender"] or "male"
        data["goal"]   = last["goal"]   or "maintain"

        kg_fat    = round(last["weight"] * last["fat"]    / 100, 1)
        kg_muscle = round(last["weight"] * last["muscle"] / 100, 1)
        kg_other  = round(last["weight"] - kg_fat - kg_muscle, 1)
        bmi       = round(last["weight"] / ((last["height"] / 100) ** 2), 1)
        bmi_pct   = min(100, max(0, int((bmi - 15) / 25 * 100)))

        h_m       = last["height"] / 100
        ideal_min = round(18.5 * h_m ** 2, 1)
        ideal_max = round(25.0 * h_m ** 2, 1)

        targets  = compute_targets(last)
        calories = targets.get('calories', 0)
        protein  = targets.get('protein', 0)
        fats     = targets.get('fats', 0)
        carbs    = targets.get('carbs', 0)
        bmr      = targets.get('bmr', 0)
        tdee     = targets.get('tdee', 0)

        if bmi < 18.5:   bmi_label = "Insuffisance pondérale"
        elif bmi < 25:   bmi_label = "Poids normal"
        elif bmi < 30:   bmi_label = "Surpoids"
        else:            bmi_label = "Obésité"

        data.update({
            "kg_fat": kg_fat, "kg_muscle": kg_muscle, "kg_other": kg_other,
            "bmi": bmi, "bmi_pct": bmi_pct, "bmi_label": bmi_label,
            "ideal_min": ideal_min, "ideal_max": ideal_max,
            "calories": calories, "protein": protein, "carbs": carbs,
            "fats": fats, "bmr": bmr, "tdee": tdee,
        })

    history = db.execute("""
        SELECT weight, fat, muscle, date(date) as day
        FROM body_stats ORDER BY date ASC
    """).fetchall()
    weight_labels  = [h['day']    for h in history]
    weight_values  = [h['weight'] for h in history]
    fat_values     = [h['fat']    for h in history]
    muscle_values  = [h['muscle'] for h in history]

    db.close()

    return render_template("profile.html",
        weight_labels=weight_labels,
        weight_values=weight_values,
        fat_values=fat_values,
        muscle_values=muscle_values,
        **data
    )


@app.route("/profile/delete/<int:stat_id>", methods=["POST"])
def delete_stat(stat_id):
    db = get_db()
    db.execute("DELETE FROM body_stats WHERE id=?", (stat_id,))
    db.commit()
    db.close()
    return redirect("/profile")


# ── TRAINING ───────────────────────────────────────────────────
@app.route("/training", methods=["GET", "POST"])
def training():
    db = get_db()
    exercises = db.execute(
        "SELECT * FROM exercises ORDER BY category, name"
    ).fetchall()
    result = None

    if request.method == "POST":
        ex_id      = int(request.form["exercise_id"])
        duration   = int(float(request.form.get("duration") or 0))
        sets       = int(float(request.form.get("sets") or 1))
        reps_actual= int(float(request.form.get("reps_actual") or 0))
        weight_used= float(request.form.get("weight_used") or 0)
        notes      = request.form.get("notes", "").strip()

        ex = db.execute("SELECT * FROM exercises WHERE id=?", (ex_id,)).fetchone()
        if not ex:
            db.close()
            return redirect("/training")
        is_strength = (ex['category'] == 'musculation')

        # For calorie calc: cardio uses duration, strength defaults to 30 min
        calc_duration = duration if duration > 0 else (30 if is_strength else 0)
        calories_burned = round(ex["calories_burn"] * calc_duration, 1)

        # reps column stores duration (for cardio) or calc_duration (for strength)
        db.execute("""
            INSERT INTO workouts (exercise_id, reps, sets, reps_actual, weight_used, notes)
            VALUES (?,?,?,?,?,?)
        """, (ex_id, calc_duration, sets, reps_actual, weight_used, notes))
        db.commit()

        result = {
            "name": ex["name"], "duration": calc_duration,
            "calories": calories_burned, "category": ex["category"],
            "sets": sets, "reps": reps_actual, "weight": weight_used
        }

    workout_history = db.execute("""
        SELECT w.id, e.name, e.category, w.reps as duration,
               w.sets, w.reps_actual, w.weight_used,
               ROUND(e.calories_burn * w.reps, 0) as calories_burned,
               date(w.date) as day
        FROM workouts w JOIN exercises e ON w.exercise_id = e.id
        ORDER BY w.date DESC LIMIT 30
    """).fetchall()

    weekly_burned = db.execute("""
        SELECT COALESCE(SUM(ROUND(e.calories_burn * w.reps, 0)), 0) as total
        FROM workouts w JOIN exercises e ON w.exercise_id = e.id
        WHERE date(w.date) >= date('now', '-7 days')
    """).fetchone()['total']

    weekly_sessions = db.execute("""
        SELECT COUNT(DISTINCT date(date)) as cnt
        FROM workouts
        WHERE date(date) >= date('now', '-7 days')
    """).fetchone()['cnt']

    db.close()

    return render_template("training.html",
        exercises=exercises,
        result=result,
        workout_history=workout_history,
        weekly_burned=round(weekly_burned),
        weekly_sessions=weekly_sessions
    )


@app.route("/exercises/add", methods=["POST"])
def add_exercise():
    db = get_db()
    db.execute(
        "INSERT INTO exercises (name, calories_burn, category) VALUES (?,?,?)",
        (request.form['name'].strip(), float(request.form['calories_burn']),
         request.form.get('category', 'cardio'))
    )
    db.commit()
    db.close()
    return redirect("/training")


@app.route("/exercises/delete/<int:ex_id>", methods=["POST"])
def delete_exercise(ex_id):
    db = get_db()
    db.execute("DELETE FROM exercises WHERE id=?", (ex_id,))
    db.commit()
    db.close()
    return redirect("/training")


@app.route("/workouts/delete/<int:workout_id>", methods=["POST"])
def delete_workout(workout_id):
    db = get_db()
    db.execute("DELETE FROM workouts WHERE id=?", (workout_id,))
    db.commit()
    db.close()
    return redirect("/training")


# ── PROGRESS ───────────────────────────────────────────────────
@app.route("/progress")
def progress():
    db = get_db()

    cal_history = db.execute("""
        SELECT date(m.date) as day,
               ROUND(SUM(f.calories * m.quantity / 100), 0) as total_cal,
               ROUND(SUM(f.protein  * m.quantity / 100), 0) as total_prot,
               ROUND(SUM(f.carbs    * m.quantity / 100), 0) as total_carbs,
               ROUND(SUM(f.fats     * m.quantity / 100), 0) as total_fats
        FROM meals m JOIN food f ON m.food_id = f.id
        GROUP BY date(m.date)
        ORDER BY day DESC LIMIT 30
    """).fetchall()
    cal_history = list(reversed(cal_history))

    weight_history = db.execute("""
        SELECT weight, fat, muscle, date(date) as day
        FROM body_stats ORDER BY date ASC
    """).fetchall()

    burn_history = db.execute("""
        SELECT date(w.date) as day,
               ROUND(SUM(e.calories_burn * w.reps), 0) as total_burned
        FROM workouts w JOIN exercises e ON w.exercise_id = e.id
        GROUP BY date(w.date)
        ORDER BY day DESC LIMIT 14
    """).fetchall()
    burn_history = list(reversed(burn_history))

    last = db.execute("SELECT * FROM body_stats ORDER BY id DESC LIMIT 1").fetchone()
    targets = compute_targets(last)

    avg = db.execute("""
        SELECT
            ROUND(AVG(dc), 0) as avg_cal,
            ROUND(AVG(dp), 0) as avg_prot,
            ROUND(AVG(dg), 0) as avg_carbs,
            ROUND(AVG(dl), 0) as avg_fats
        FROM (
            SELECT date(m.date) as day,
                   SUM(f.calories * m.quantity / 100) as dc,
                   SUM(f.protein  * m.quantity / 100) as dp,
                   SUM(f.carbs    * m.quantity / 100) as dg,
                   SUM(f.fats     * m.quantity / 100) as dl
            FROM meals m JOIN food f ON m.food_id = f.id
            WHERE date(m.date) >= date('now', '-7 days')
            GROUP BY date(m.date)
        )
    """).fetchone()

    db.close()

    return render_template("progress.html",
        cal_labels=[r['day'] for r in cal_history],
        cal_values=[int(r['total_cal']) for r in cal_history],
        prot_values=[int(r['total_prot']) for r in cal_history],
        carbs_values=[int(r['total_carbs']) for r in cal_history],
        fats_values=[int(r['total_fats']) for r in cal_history],
        weight_labels=[r['day'] for r in weight_history],
        weight_values=[r['weight'] for r in weight_history],
        fat_values=[r['fat'] for r in weight_history],
        muscle_values=[r['muscle'] for r in weight_history],
        burn_labels=[r['day'] for r in burn_history],
        burn_values=[int(r['total_burned']) for r in burn_history],
        targets=targets,
        avg_cal=int(avg['avg_cal'] or 0),
        avg_prot=int(avg['avg_prot'] or 0),
        avg_carbs=int(avg['avg_carbs'] or 0),
        avg_fats=int(avg['avg_fats'] or 0),
        has_profile=bool(last)
    )


# ── API ────────────────────────────────────────────────────────
@app.route("/api/calories-history")
def calories_history():
    db = get_db()
    rows = db.execute("""
        SELECT date(m.date) as day,
               ROUND(SUM(f.calories * m.quantity / 100), 0) as total_cal
        FROM meals m JOIN food f ON m.food_id = f.id
        GROUP BY date(m.date)
        ORDER BY day DESC LIMIT 7
    """).fetchall()
    db.close()
    data = [{"date": r['day'], "calories": int(r['total_cal'])} for r in rows]
    data.reverse()
    return jsonify(data)


@app.route("/api/macros-today")
def macros_today():
    db = get_db()
    row = db.execute("""
        SELECT
            ROUND(SUM(f.protein * m.quantity / 100), 1) as protein,
            ROUND(SUM(f.carbs   * m.quantity / 100), 1) as carbs,
            ROUND(SUM(f.fats    * m.quantity / 100), 1) as fats
        FROM meals m JOIN food f ON m.food_id = f.id
        WHERE date(m.date) = date('now')
    """).fetchone()
    db.close()
    return jsonify({
        "protein": float(row['protein'] or 0),
        "carbs":   float(row['carbs']   or 0),
        "fats":    float(row['fats']    or 0),
    })


if __name__ == "__main__":
    app.run(debug=True)
