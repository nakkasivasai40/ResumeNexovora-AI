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
            password TEXT NOT NULL,
            role TEXT DEFAULT 'student'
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
    # Auto-create the Demo Student from index.html if not present
    cursor.execute("SELECT id FROM users WHERE email = ?", ("rahul@student.com",))
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
            ("Rahul", "rahul@student.com", "Student@123", "student")
        )
    conn.commit()
    conn.close()

init_db()

# -------------------- LIVE JOBS API (JSearch / RapidAPI) --------------------
def fetch_live_jobs(query="Python developer", job_type="All", num_pages=1):
    api_key = os.environ.get("RAPIDAPI_KEY")
    if not api_key:
        print("RAPIDAPI_KEY is missing in Render Environment Variables!")
        return []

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

# -------------------- MAIN ROUTE --------------------
@app.route("/")
def home():
    return render_template("index.html")

# -------------------- AUTH ROUTES --------------------
@app.route("/student/login", methods=["GET", "POST"])
def student_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, name, email FROM users WHERE email = ? AND password = ?",
            (email, password)
        )
        user = cursor.fetchone()
        conn.close()
        if user:
            session["student_id"] = user[0]
            session["student_name"] = user[1]
            session["student_email"] = user[2]
            return redirect(url_for("student_dashboard"))
        flash("Invalid email or password", "danger")
    return render_template("auth/student_login.html")

@app.route("/student/register", methods=["GET", "POST"])
@app.route("/student/signup", methods=["GET", "POST"])
def student_register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()
        try:
            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, password)
            )
            conn.commit()
            conn.close()
            flash("Account created! Please login.", "success")
            return redirect(url_for("student_login"))
        except sqlite3.IntegrityError:
            flash("Email already exists.", "danger")
    return render_template("auth/student_signup.html")

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username") or request.form.get("email", "")
        password = request.form.get("password", "")
        admin_user = os.environ.get("ADMIN_USERNAME", "admin")
        admin_pass = os.environ.get("ADMIN_PASSWORD", "admin123")
        if username == admin_user and password == admin_pass:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Invalid admin credentials", "danger")
    return render_template("auth/admin_login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# -------------------- STUDENT ROUTES --------------------
@app.route("/student/dashboard")
def student_dashboard():
    student_name = session.get("student_name", "Student")
    student_email = session.get("student_email", "rahul@student.com")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Fetch jobs for Recommended Jobs widget
    cursor.execute("SELECT title, company, location, type FROM jobs ORDER BY created_at DESC LIMIT 4")
    job_rows = cursor.fetchall()
    recommended_jobs = [
        {"title": r[0], "company": r[1], "location": r[2], "type": r[3]}
        for r in job_rows
    ]

    # Count internships & applied jobs
    cursor.execute("SELECT COUNT(*) FROM jobs WHERE type = 'Internship'")
    internship_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM applications WHERE student_email = ?", (student_email,))
    jobs_applied = cursor.fetchone()[0]

    conn.close()

    # If no admin jobs exist yet, show clean starter recommendations
    if not recommended_jobs:
        recommended_jobs = [
            {"title": "Python Developer", "company": "TCS", "location": "Hyderabad, India", "type": "Full-Time"},
            {"title": "Software Intern", "company": "Infosys", "location": "Bengaluru, India", "type": "Internship"},
        ]
        internship_count = 1

    # Starter roadmap steps expected as (title, desc) tuples
    roadmap_steps = [
        ("Optimize Your Resume", "Upload your latest PDF resume to check ATS score and missing keywords."),
        ("Apply for Live Jobs", "Explore real-time Python & Software Developer roles in Explore Jobs."),
        ("Practice Interviews", "Use Interview Prep to sharpen technical and HR round answers."),
    ]

    return render_template(
        "student/dashboard.html",
        user={"full_name": student_name, "email": student_email},
        ats_score=78,
        readiness_score=82,
        recommended_jobs=recommended_jobs,
        total_resumes=0,
        jobs_applied=jobs_applied,
        internship_count=internship_count,
        skill_gaps_count=3,
        resumes=[],
        roadmap_steps=roadmap_steps
    )

@app.route("/jobs")
@app.route("/student/jobs")
def student_jobs():
    search_query = request.args.get("q", "Python developer").strip()
    job_type = request.args.get("type", "All").strip()

    live_jobs = fetch_live_jobs(query=search_query, job_type=job_type)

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
    return render_template("student/jobs.html", jobs=all_jobs, query=search_query, active_type=job_type)

@app.route("/student/analyzer")
def student_analyzer():
    return render_template("student/analyzer.html")

@app.route("/student/applications")
def student_applications():
    return render_template("student/applications.html")

@app.route("/student/compare")
def student_compare():
    return render_template("student/compare.html")

@app.route("/student/history")
def student_history():
    return render_template("student/history.html")

@app.route("/student/interview-prep")
def student_interview_prep():
    return render_template("student/interview_prep.html")

@app.route("/student/jd-matcher")
def student_jd_matcher():
    return render_template("student/jd_matcher.html")

@app.route("/student/profile")
def student_profile():
    return render_template("student/profile.html")

@app.route("/student/roadmap")
def student_roadmap():
    return render_template("student/roadmap.html")

# -------------------- ADMIN ROUTES --------------------
@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin/dashboard.html")

@app.route("/admin/applications")
def admin_applications():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin/applications.html")

@app.route("/admin/manage-jobs")
def admin_manage_jobs():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin/manage_jobs.html")

@app.route("/admin/manage-users")
def admin_manage_users():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin/manage_users.html")

@app.route("/admin/security-logs")
def admin_security_logs():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin/security_logs.html")

@app.route("/admin/add-job", methods=["POST"])
def add_job():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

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
    return redirect(url_for("admin_manage_jobs"))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
