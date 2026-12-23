import os
import sqlite3
import requests
from flask import Flask, render_template, request, redirect, url_for, session, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "resumenexovora_secret_key_2026")

DB_NAME = "database.db"

# -------------------- DATABASE SETUP --------------------
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            location TEXT NOT NULL,
            type TEXT NOT NULL,
            skills TEXT,
            salary TEXT,
            description TEXT,
            apply_link TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            student_email TEXT NOT NULL,
            job_title TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

init_db()

# -------------------- LIVE JOBS API (JSearch / RapidAPI) --------------------
def fetch_live_jobs(query="software developer", job_type="All", num_pages=1):
    api_key = os.environ.get("RAPIDAPI_KEY")
    if not api_key:
        print("RAPIDAPI_KEY is missing in Render Environment Variables!")
        return []

    # Filter based on All / Full-Time / Internship
    if job_type == "Internship":
        full_query = f"{query} intern India"
    elif job_type == "Full-Time":
        full_query = f"{query} full time India"
    else:
        full_query = f"{query} jobs India"

    url = "https://jsearch.p.rapidapi.com/search"
    querystring = {
        "query": full_query,
        "page": "1",
        "num_pages": str(num_pages),
        "country": "in"
    }
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": "jsearch.p.rapidapi.com"
    }

    try:
        response = requests.get(url, headers=headers, params=querystring, timeout=15)
        data = response.json().get("data", [])
        jobs_list = []

        for item in data:
            emp_type = item.get("job_employment_type") or "FULLTIME"
            display_type = "Internship" if "INTERN" in emp_type.upper() else "Full-Time"

            city = item.get("job_city") or ""
            country = item.get("job_country") or "India"
            location = f"{city}, {country}".strip(", ")

            # Short description
            desc = (item.get("job_description") or "")[:140] + "..."

            jobs_list.append({
                "title": item.get("job_title", "Software Role"),
                "company": item.get("employer_name", "Company"),
                "location": location if location else "Remote / India",
                "type": display_type,
                "description": desc,
                "salary": "Not Disclosed",
                "skills": [],
                "apply_link": item.get("job_apply_link", "#"),
                "is_live": True
            })
        return jobs_list
    except Exception as e:
        print("Live Jobs API Error:", e)
        return []

# -------------------- BREVO EMAIL NOTIFICATION --------------------
def send_selection_email(student_email, student_name, job_title, status="Selected"):
    api_key = os.environ.get("BREVO_API_KEY")
    sender_email = os.environ.get("SENDER_EMAIL")
    if not api_key or not sender_email:
        return False

    url = "https://api.brevo.com/v3/smtp/email"
    headers = {
        "accept": "application/json",
        "api-key": api_key,
        "content-type": "application/json"
    }
    color = "green" if status == "Selected" else "#d9534f"
    payload = {
        "sender": {"name": "ResumeNexovora AI", "email": sender_email},
        "to": [{"email": student_email, "name": student_name}],
        "subject": f"Application Update: {status} for {job_title}",
        "htmlContent": f"""
            <h3>Hi {student_name},</h3>
            <p>Your application for <b>{job_title}</b> on <b>ResumeNexovora AI</b> has been updated to:
            <span style="color:{color}; font-weight:bold;">{status}</span>.</p>
            <p>Best regards,<br>ResumeNexovora AI Team</p>
        """
    }
    try:
        res = requests.post(url, json=payload, headers=headers, timeout=10)
        return res.status_code in (200, 201)
    except Exception as e:
        print("Email Error:", e)
        return False

# -------------------- MAIN ROUTES --------------------
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/jobs")
@app.route("/student/jobs")
def jobs():
    search_query = request.args.get("q", "Python developer").strip()
    job_type = request.args.get("type", "All").strip()

    # 1. Fetch Live Jobs from RapidAPI (JSearch)
    live_jobs = fetch_live_jobs(query=search_query, job_type=job_type)

    # 2. Fetch Admin-posted jobs from SQLite (Optional manual jobs)
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    if job_type in ("Full-Time", "Internship"):
        cursor.execute(
            "SELECT title, company, location, type, skills, salary, description, apply_link FROM jobs WHERE type = ? ORDER BY created_at DESC",
            (job_type,)
        )
    else:
        cursor.execute(
            "SELECT title, company, location, type, skills, salary, description, apply_link FROM jobs ORDER BY created_at DESC"
        )
    rows = cursor.fetchall()
    conn.close()

    admin_jobs = []
    for r in rows:
        admin_jobs.append({
            "title": r[0],
            "company": r[1],
            "location": r[2],
            "type": r[3],
            "skills": [s.strip() for s in (r[4] or "").split(",") if s.strip()],
            "salary": r[5] or "Not Disclosed",
            "description": r[6] or "",
            "apply_link": r[7] or "#",
            "is_live": False
        })

    all_jobs = admin_jobs + live_jobs
    return render_template("jobs.html", jobs=all_jobs, query=search_query, active_type=job_type)

# -------------------- ADMIN ROUTES --------------------
@app.route("/admin/add-job", methods=["POST"])
def add_job():
    if not session.get("admin_logged_in"):
        return redirect("/admin/login")

    title = request.form.get("title")
    company = request.form.get("company")
    location = request.form.get("location")
    job_type = request.form.get("type", "Full-Time")
    skills = request.form.get("skills", "")
    salary = request.form.get("salary", "")
    description = request.form.get("description", "")
    apply_link = request.form.get("apply_link", "")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO jobs (title, company, location, type, skills, salary, description, apply_link)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (title, company, location, job_type, skills, salary, description, apply_link))
    conn.commit()
    conn.close()

    flash("Job / Internship posted successfully!", "success")
    return redirect("/admin/dashboard")

@app.route("/admin/update-status/<int:app_id>", methods=["POST"])
def update_status(app_id):
    if not session.get("admin_logged_in"):
        return redirect("/admin/login")

    new_status = request.form.get("status", "Selected")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE applications SET status = ? WHERE id = ?", (new_status, app_id))
    cursor.execute("SELECT student_name, student_email, job_title FROM applications WHERE id = ?", (app_id,))
    app_data = cursor.fetchone()
    conn.commit()
    conn.close()

    if app_data:
        student_name, student_email, job_title = app_data
        send_selection_email(student_email, student_name, job_title, new_status)

    flash(f"Status updated to {new_status} and email notification sent!", "success")
    return redirect("/admin/dashboard")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
