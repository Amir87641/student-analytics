from flask import Flask, request, jsonify, session, render_template
from flask_socketio import SocketIO, emit
from flask_bcrypt import Bcrypt
import psycopg2
import psycopg2.extras
from Analytics import get_analytics
from datetime import datetime

app = Flask(__name__)
app.secret_key = "your_secret_key_here"
socketio = SocketIO(app, cors_allowed_origins="*")
bcrypt = Bcrypt(app)


def get_db():
    return psycopg2.connect(
        host="localhost",
        database="taskdb",
        user="postgres",
        password="1234"
    )


def login_required():
    return session.get("user_id")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json()
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400

    hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")

    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (username, password) VALUES (%s, %s)",
            (username, hashed_pw)
        )
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "User registered successfully"}), 201

    except psycopg2.errors.UniqueViolation:
        return jsonify({"error": "Username already exists"}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    try:
        conn = get_db()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cur.fetchone()
        cur.close()
        conn.close()

        if user and bcrypt.check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return jsonify({"message": "Login successful", "username": user["username"]}), 200
        else:
            return jsonify({"error": "Invalid username or password"}), 401

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out successfully"}), 200


@app.route("/api/tasks", methods=["GET"])
def get_tasks():
    user_id = login_required()
    if not user_id:
        return jsonify({"error": "Please login first"}), 401

    try:
        conn = get_db()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(
            "SELECT * FROM tasks WHERE user_id = %s ORDER BY created_date DESC",
            (user_id,)
        )
        tasks = cur.fetchall()

        tasks_list = []
        for task in tasks:
            t = dict(task)
            t["created_date"] = t["created_date"].strftime("%Y-%m-%d %H:%M")
            tasks_list.append(t)

        analytics = get_analytics(user_id, conn)

        cur.close()
        conn.close()

        return jsonify({"tasks": tasks_list, "analytics": analytics}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/tasks", methods=["POST"])
def add_task():
    user_id = login_required()
    if not user_id:
        return jsonify({"error": "Please login first"}), 401

    data = request.get_json()
    title = data.get("title", "").strip()
    description = data.get("description", "").strip()
    priority = data.get("priority", "medium")
    status = data.get("status", "pending")

    if not title:
        return jsonify({"error": "Title is required"}), 400

    try:
        conn = get_db()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(
            """INSERT INTO tasks (user_id, title, description, priority, status)
               VALUES (%s, %s, %s, %s, %s) RETURNING *""",
            (user_id, title, description, priority, status)
        )
        new_task = dict(cur.fetchone())
        new_task["created_date"] = new_task["created_date"].strftime("%Y-%m-%d %H:%M")
        conn.commit()
        cur.close()
        conn.close()

        socketio.emit("task_update", {
            "action": "added",
            "task": new_task
        })

        return jsonify({"message": "Task added", "task": new_task}), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/tasks/<int:task_id>", methods=["PUT"])
def update_task(task_id):
    user_id = login_required()
    if not user_id:
        return jsonify({"error": "Please login first"}), 401

    data = request.get_json()

    try:
        conn = get_db()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        fields = []
        values = []
        for field in ["title", "description", "priority", "status"]:
            if field in data:
                fields.append(f"{field} = %s")
                values.append(data[field])

        if not fields:
            return jsonify({"error": "No fields to update"}), 400

        values.extend([task_id, user_id])
        cur.execute(
            f"UPDATE tasks SET {', '.join(fields)} WHERE id = %s AND user_id = %s RETURNING *",
            values
        )
        updated = cur.fetchone()
        conn.commit()
        cur.close()
        conn.close()

        if not updated:
            return jsonify({"error": "Task not found"}), 404

        updated = dict(updated)
        updated["created_date"] = updated["created_date"].strftime("%Y-%m-%d %H:%M")

        socketio.emit("task_update", {"action": "updated", "task": updated})

        return jsonify({"message": "Task updated", "task": updated}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    user_id = login_required()
    if not user_id:
        return jsonify({"error": "Please login first"}), 401

    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM tasks WHERE id = %s AND user_id = %s",
            (task_id, user_id)
        )
        deleted_count = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()

        if deleted_count == 0:
            return jsonify({"error": "Task not found"}), 404

        socketio.emit("task_update", {"action": "deleted", "task_id": task_id})

        return jsonify({"message": "Task deleted"}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/analytics", methods=["GET"])
def analytics():
    user_id = login_required()
    if not user_id:
        return jsonify({"error": "Please login first"}), 401

    try:
        conn = get_db()
        result = get_analytics(user_id, conn)
        conn.close()
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@socketio.on("connect")
def handle_connect():
    print("Client connected via WebSocket")
    emit("notification", {"msg": "Connected to real-time updates!"})

@socketio.on("disconnect")
def handle_disconnect():
    print("Client disconnected")

if __name__ == "__main__":
    socketio.run(app, debug=True, port=5000)