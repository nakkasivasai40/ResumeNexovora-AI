import os
import sqlite3
import requests
from flask import Flask, render_template, request, redirect, url_for, session, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "resumenexovora_secret_key_2026")

DB_NAME = "database.db"
ROLES = [
    "Software Developer",
    "Python Full Stack Developer",
    "Data Analyst",
    "AI / ML Engineer",
    "IoT / Embedded Engineer",
    "Frontend Developer"
]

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
            role TEXT DEFAULT 'student',
            college TEXT DEFAULT 'Your College / University',
            target_role TEXT DEFAULT 'Software Developer',
            status TEXT DEFAULT 'Active'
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
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            student_email TEXT NOT NULL,
            job_title TEXT NOT NULL,
            company TEXT DEFAULT 'Hiring Partner',
            status TEXT DEFAULT 'Applied',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_email TEXT NOT NULL,
            filename TEXT NOT NULL,
            ats_score INTEGER NOT NULL,
            readiness_score INTEGER NOT NULL,
            word_count INTEGER DEFAULT 0,
            matched_skills TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT,
            platform TEXT,
            course_link TEXT NOT NULL,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Safe migrations for existing database.db
    for sql in [
        "ALTER TABLE users ADD COLUMN status TEXT DEFAULT 'Active'",
        "ALTER TABLE jobs ADD COLUMN is_active INTEGER DEFAULT 1",
        "ALTER TABLE applications ADD COLUMN company TEXT DEFAULT 'Hiring Partner'",
        "ALTER TABLE resumes ADD COLUMN matched_skills TEXT DEFAULT ''"
    ]:
        try:
            cursor.execute(sql)
        except sqlite3.OperationalError:
            pass

    # Auto-create the Demo Student from index.html if not present
    cursor.execute("SELECT id FROM users WHERE email = ?", ("rahul@student.com",))
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO users (name, email, password, role, college, target_role, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("Rahul", "rahul@student.com", "Student@123", "student", "Your College / University", "Software Developer", "Active")
        )
    conn.commit()
    conn.close()

init_db()

# Helper to always return a complete user dict expected by layout.html and all student pages
def get_current_user():
    return {
        "full_name": session.get("student_name") or session.get("user_name") or "Rahul",
        "email": session.get("student_email") or session.get("user_email") or "rahul@student.com",
        "college": session.get("student_college", "Your College / University"),
        "target_role": session.get("student_target_role", "Software Developer")
    }

# -------------------- LIVE JOBS API (JSearch / RapidAPI) --------------------
def fetch_live_jobs(query="Python developer", job_type="All", num_pages=1):
    api_key = os.environ.get("RAPIDAPI_KEY")
    if not api_key:
        print("RAPIDAPI_KEY is missing in Render Environment Variables!", flush=True)
        return []

    if job_type == "Internship":
        full_query = f"{query} intern India"
    elif job_type == "Full-Time":
        full_query = f"{query} full time India"
    else:
        full_query = f"{query} jobs India"

    url = "https://jsearch.p.rapidapi.com/search-v2"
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

    jobs_list = []

    try:
        response = requests.get(url, headers=headers, params=querystring, timeout=15)
        print("JSearch Status:", response.status_code, flush=True)
        raw_data = response.json().get("data", [])
        if isinstance(raw_data, dict):
            data = raw_data.get("jobs", [])
        else:
            data = raw_data

        for item in data:
            emp_type = str(item.get("job_employment_type") or "FULLTIME")
            display_type = "Internship" if "INTERN" in emp_type.upper() else "Full-Time"

            city = str(item.get("job_city") or "")
            country = str(item.get("job_country") or "India")
            location = f"{city}, {country}".strip(", ")
            desc = str(item.get("job_description") or "")[:140] + "..."

            apply_url = item.get("job_apply_link") or item.get("job_google_link") or "#"
            min_sal = item.get("job_min_salary")
            max_sal = item.get("job_max_salary")
            salary = f"{min_sal} - {max_sal}" if min_sal and max_sal else "Not Disclosed"

            jobs_list.append({
                "title": item.get("job_title") or "Software Role",
                "company": item.get("employer_name") or "Company",
                "location": location if location else "Remote / India",
                "type": display_type,
                "description": desc,
                "skills": [],
                "salary": salary,
                "apply_link": apply_url
            })

        return jobs_list
    except Exception as e:
        print("Live Jobs API Error:", e, flush=True)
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
            "SELECT id, name, email, status, college, target_role FROM users WHERE email = ? AND password = ?",
            (email, password)
        )
        user = cursor.fetchone()
        conn.close()
        if user:
            if user[3] == "Suspended":
                flash("Your account has been suspended by admin.", "danger")
                return render_template("auth/student_login.html")
            session["student_id"] = user[0]
            session["student_name"] = user[1]
            session["student_email"] = user[2]
            session["user_name"] = user[1]
            session["user_email"] = user[2]
            session["student_college"] = user[4] or "Your College / University"
            session["student_target_role"] = user[5] or "Software Developer"
            return redirect(url_for("student_dashboard"))
        flash("Invalid email or password", "danger")
    return render_template("auth/student_login.html")

@app.route("/student/register", methods=["GET", "POST"])
@app.route("/student/signup", methods=["GET", "POST"])
def student_register():
    if request.method == "POST":
        name = (request.form.get("full_name") or request.form.get("name") or "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()
        college = (request.form.get("college") or "Your College / University").strip()
        target_role = (request.form.get("target_role") or "Software Developer").strip()
        try:
            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (name, email, password, college, target_role, status) VALUES (?, ?, ?, ?, ?, 'Active')",
                (name, email, password, college, target_role)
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
        username = (request.form.get("username") or request.form.get("email") or "").strip()
        password = (request.form.get("password") or "").strip()

        # Render Environment Variables lo ADMIN_EMAIL leda ADMIN_USERNAME set cheyochu
        admin_user = (os.environ.get("ADMIN_EMAIL") or os.environ.get("ADMIN_USERNAME") or "admin").strip()
        admin_pass = os.environ.get("ADMIN_PASSWORD", "admin123").strip()

        if username.lower() == admin_user.lower() and password == admin_pass:
            session["admin_logged_in"] = True
            session["user_email"] = username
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
    user = get_current_user()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT title, company, location, type FROM jobs WHERE is_active = 1 ORDER BY created_at DESC LIMIT 4")
    job_rows = cursor.fetchall()
    recommended_jobs = [
        {"title": r[0], "company": r[1], "location": r[2], "type": r[3]}
        for r in job_rows
    ]

    cursor.execute("SELECT COUNT(*) FROM jobs WHERE type = 'Internship' AND is_active = 1")
    internship_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM applications WHERE student_email = ?", (user["email"],))
    jobs_applied = cursor.fetchone()[0]

    cursor.execute(
        "SELECT id, filename, ats_score, readiness_score, matched_skills, created_at FROM resumes WHERE student_email = ? ORDER BY created_at DESC",
        (user["email"],)
    )
    resume_rows = cursor.fetchall()
    conn.close()

    total_resumes = len(resume_rows)
    ats_score = resume_rows[0][2] if resume_rows else 0
    readiness_score = resume_rows[0][3] if resume_rows else 0
    resumes = [
        {
            "id": r[0],
            "file_name": r[1],
            "filename": r[1],
            "ats_score": r[2],
            "readiness_score": r[3],
            "matched_skills": r[4] or "",
            "uploaded_at": r[5],
            "created_at": r[5],
            "student_name": user["full_name"]
        }
        for r in resume_rows
    ]

    if not recommended_jobs:
        recommended_jobs = [
            {"title": "Python Developer", "company": "TCS", "location": "Hyderabad, India", "type": "Full-Time"},
            {"title": "Software Intern", "company": "Infosys", "location": "Bengaluru, India", "type": "Internship"},
        ]
        internship_count = 1

    roadmap_steps = [
        ("Optimize Your Resume", "Upload your latest PDF resume to check ATS score and missing keywords."),
        ("Apply for Live Jobs", "Explore real-time Python & Software Developer roles in Explore Jobs."),
        ("Practice Interviews", "Use Interview Prep to sharpen technical and HR round answers."),
    ]

    return render_template(
        "student/dashboard.html",
        active_page="dashboard",
        user=user,
        ats_score=ats_score,
        readiness_score=readiness_score,
        recommended_jobs=recommended_jobs,
        total_resumes=total_resumes,
        jobs_applied=jobs_applied,
        internship_count=internship_count,
        skill_gaps_count=3,
        resumes=resumes,
        roadmap_steps=roadmap_steps
    )

@app.route("/jobs")
@app.route("/student/jobs")
def student_jobs():
    user = get_current_user()
    search_query = request.args.get("q", "Python developer").strip()
    job_type = request.args.get("type", "All").strip()

    raw_live_jobs = fetch_live_jobs(query=search_query, job_type=job_type)
    live_jobs = []
    for idx, j in enumerate(raw_live_jobs, start=1000):
        live_jobs.append({
            "id": idx,
            "title": j["title"],
            "company": j["company"],
            "location": j["location"],
            "job_type": j["type"],
            "fit_score": 82,
            "description": j["description"],
            "required_skills": j["skills"] if j["skills"] else ["Python", "SQL"],
            "package": j["salary"],
            "applied": False,
            "apply_link": j["apply_link"]
        })

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    if job_type in ("Full-Time", "Internship"):
        cursor.execute(
            "SELECT id, title, company, location, type, skills, salary, description, apply_link FROM jobs WHERE type = ? AND is_active = 1 ORDER BY created_at DESC",
            (job_type,)
        )
    else:
        cursor.execute(
            "SELECT id, title, company, location, type, skills, salary, description, apply_link FROM jobs WHERE is_active = 1 ORDER BY created_at DESC"
        )
    rows = cursor.fetchall()

    cursor.execute("SELECT job_title FROM applications WHERE student_email = ?", (user["email"],))
    applied_titles = {r[0] for r in cursor.fetchall()}
    conn.close()

    admin_jobs = []
    for r in rows:
        admin_jobs.append({
            "id": r[0],
            "title": r[1],
            "company": r[2],
            "location": r[3],
            "job_type": r[4],
            "fit_score": 88,
            "required_skills": [s.strip() for s in (r[5] or "").split(",") if s.strip()],
            "package": r[6] or "Not Disclosed",
            "description": r[7] or "",
            "apply_link": r[8] or "#",
            "applied": r[1] in applied_titles
        })

    all_jobs = admin_jobs + live_jobs

    if not all_jobs:
        all_jobs = [
            {
                "id": 1,
                "title": "Python Full Stack Developer",
                "company": "TCS",
                "location": "Hyderabad, India",
                "job_type": "Full-Time",
                "fit_score": 90,
                "required_skills": ["Python", "Flask", "SQL", "HTML/CSS"],
                "package": "4.5 - 7 LPA",
                "description": "Build and maintain scalable web applications using Python, Flask, and SQL databases.",
                "applied": "Python Full Stack Developer" in applied_titles
            },
            {
                "id": 2,
                "title": "Software Engineering Intern",
                "company": "Infosys",
                "location": "Bengaluru, India",
                "job_type": "Internship",
                "fit_score": 84,
                "required_skills": ["Python", "Problem Solving", "Git"],
                "package": "₹20,000 / month",
                "description": "Work with engineering teams on backend APIs, testing, and automation.",
                "applied": "Software Engineering Intern" in applied_titles
            }
        ]

    return render_template(
        "student/jobs.html",
        active_page="jobs",
        user=user,
        jobs=all_jobs,
        current_type=job_type,
        current_query=search_query
    )

@app.route("/student/apply/<int:job_id>", methods=["POST"])
def apply_job(job_id):
    user = get_current_user()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT title, company FROM jobs WHERE id = ?", (job_id,))
    row = cursor.fetchone()
    job_title = row[0] if row else f"Role #{job_id}"
    company = row[1] if row else "Hiring Partner"

    cursor.execute(
        "INSERT INTO applications (student_name, student_email, job_title, company, status) VALUES (?, ?, ?, ?, ?)",
        (user["full_name"], user["email"], job_title, company, "Applied")
    )
    conn.commit()
    conn.close()

    flash(f"Applied successfully to {job_title}!", "success")
    return redirect(url_for("student_applications"))

@app.route("/student/analyzer", methods=["GET", "POST"])
def student_analyzer():
    user = get_current_user()
    result = None
    filename = "Pasted Resume"

    if request.method == "POST":
        resume_text = request.form.get("resume_text", "").strip()
        uploaded = request.files.get("resume_file")
        if uploaded and uploaded.filename:
            filename = uploaded.filename
            try:
                content = uploaded.read().decode("utf-8", errors="ignore")
                if not resume_text:
                    resume_text = content
            except Exception:
                pass

        text_lower = resume_text.lower()
        skill_pool = ["python", "flask", "sql", "sqlite", "html", "css", "javascript", "git", "api", "rest"]
        matched = [s.title() for s in skill_pool if s in text_lower]
        missing = [s.title() for s in skill_pool if s not in text_lower][:4]

        detected_sections = []
        missing_sections = []
        for sec in ["Education", "Skills", "Projects", "Experience"]:
            if sec.lower() in text_lower:
                detected_sections.append(sec)
            else:
                missing_sections.append(sec)

        word_count = len(resume_text.split())
        ats_score = min(95, 50 + len(matched) * 6 + len(detected_sections) * 5)
        readiness_score = min(96, ats_score + 4)
        matched_str = ", ".join(matched)

        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO resumes (student_email, filename, ats_score, readiness_score, word_count, matched_skills) VALUES (?, ?, ?, ?, ?, ?)",
            (user["email"], filename, ats_score, readiness_score, word_count, matched_str)
        )
        conn.commit()
        conn.close()

        result = {
            "ats_score": ats_score,
            "readiness_score": readiness_score,
            "word_count": word_count,
            "detected_sections": detected_sections,
            "missing_sections": missing_sections,
            "matched_skills": matched,
            "missing_skills": missing,
            "suggestions": [
                "Add measurable metrics (e.g., 'improved performance by 30%') to your project bullets.",
                "Include a concise summary tailored to your target role.",
                "List GitHub links for your top full-stack or Python projects."
            ]
        }

    return render_template(
        "student/analyzer.html",
        active_page="analyzer",
        user=user,
        roles=ROLES,
        result=result,
        filename=filename
    )

@app.route("/student/applications")
def student_applications():
    user = get_current_user()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT job_title, company, status, created_at FROM applications WHERE student_email = ? ORDER BY created_at DESC",
        (user["email"],)
    )
    rows = cursor.fetchall()
    conn.close()

    applications = [
        {
            "title": r[0],
            "company": r[1] or "Hiring Partner",
            "job_type": "Full-Time",
            "package": "Not Disclosed",
            "applied_at": r[3],
            "status": r[2],
            "student_name": user["full_name"]
        }
        for r in rows
    ]
    return render_template(
        "student/applications.html",
        active_page="applications",
        user=user,
        applications=applications
    )

@app.route("/student/compare")
def student_compare():
    return render_template("student/compare.html", active_page="compare", user=get_current_user(), resumes=[])

@app.route("/student/history")
def student_history():
    user = get_current_user()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, filename, ats_score, readiness_score, matched_skills, created_at FROM resumes WHERE student_email = ? ORDER BY created_at DESC",
        (user["email"],)
    )
    rows = cursor.fetchall()
    conn.close()
    resumes = [
        {
            "id": r[0],
            "file_name": r[1],
            "ats_score": r[2],
            "readiness_score": r[3],
            "matched_skills": r[4] or "",
            "uploaded_at": r[5],
            "student_name": user["full_name"]
        }
        for r in rows
    ]
    return render_template(
        "student/history.html",
        active_page="history",
        user=user,
        resumes=resumes
    )

@app.route("/student/delete-resume/<int:resume_id>", methods=["POST"])
def delete_resume(resume_id):
    user = get_current_user()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM resumes WHERE id = ? AND student_email = ?",
        (resume_id, user["email"])
    )
    conn.commit()
    conn.close()
    flash("Resume record deleted!", "success")
    return redirect(url_for("student_history"))

@app.route("/student/interview-prep")
def student_interview_prep():
    questions = [
        (
            "Python / Technical",
            "What is the difference between a list and a tuple in Python?",
            "Lists are mutable (can be modified after creation) and use square brackets [], while tuples are immutable (cannot be changed) and use parentheses (). Tuples are generally faster and safer for fixed data."
        ),
        (
            "Web / Flask",
            "What is the role of templates and Jinja2 in Flask?",
            "Flask uses Jinja2 as its template engine to dynamically inject Python variables, loops, and conditional logic into HTML pages before sending the response to the browser."
        ),
        (
            "SQL / Database",
            "What is the difference between WHERE and HAVING clauses?",
            "WHERE filters individual rows before grouping takes place, whereas HAVING filters grouped records after a GROUP BY clause is applied."
        ),
        (
            "HR / Behavioral",
            "Tell me about yourself.",
            "Start with your current degree and core technical skills, briefly highlight one or two hands-on projects you built (like ResumeNexovora AI), and finish with why you are excited about the role."
        ),
    ]
    return render_template(
        "student/interview_prep.html",
        active_page="interview",
        user=get_current_user(),
        questions=questions
    )

@app.route("/student/jd-matcher", methods=["GET", "POST"])
def student_jd_matcher():
    return render_template("student/jd_matcher.html", active_page="jd_matcher", user=get_current_user(), result=None)

@app.route("/student/profile", methods=["GET", "POST"])
def student_profile():
    user = get_current_user()
    if request.method == "POST":
        new_name = request.form.get("full_name", user["full_name"]).strip()
        new_college = request.form.get("college", "").strip()
        new_role = request.form.get("target_role", "Software Developer").strip()

        session["student_name"] = new_name
        session["user_name"] = new_name
        session["student_college"] = new_college
        session["student_target_role"] = new_role

        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET name = ?, college = ?, target_role = ? WHERE email = ?",
            (new_name, new_college, new_role, user["email"])
        )
        conn.commit()
        conn.close()

        flash("Profile updated successfully!", "success")
        return redirect(url_for("student_profile"))

    return render_template(
        "student/profile.html",
        active_page="profile",
        user=get_current_user(),
        roles=ROLES
    )

@app.route("/student/roadmap")
def student_roadmap():
    user = get_current_user()
    selected_role = request.args.get("role", user["target_role"])
    steps = [
        ("Stage 1: Core Programming", "Master Python fundamentals, data structures, loops, and OOP concepts."),
        ("Stage 2: Databases & SQL", "Learn SQLite, relational schema design, joins, and CRUD queries."),
        ("Stage 3: Web Frameworks", "Build full-stack apps with Flask, HTML/CSS, JavaScript, and REST APIs."),
        ("Stage 4: Real-World Projects", "Deploy projects on GitHub & Render and add live links to your resume."),
        ("Stage 5: Interview Readiness", "Practice aptitude, technical MCQs, and mock HR interviews consistently.")
    ]
    role_skills = ["python", "flask", "sql", "html/css", "javascript", "git", "rest apis"]
    missing_skills = ["Docker", "Unit Testing", "System Design"]

    return render_template(
        "student/roadmap.html",
        active_page="roadmap",
        user=user,
        roles=ROLES,
        selected_role=selected_role,
        steps=steps,
        role_skills=role_skills,
        missing_skills=missing_skills
    )

@app.route("/student/resume-builder")
def student_resume_builder():
    if "student_id" not in session:
        return redirect(url_for("student_login"))
    return render_template("student/resume.html", active_page="resume_builder", user=get_current_user())

@app.route("/student/courses")
def student_courses():
    user = get_current_user()
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM courses ORDER BY id DESC")
    courses = cursor.fetchall()
    conn.close()
    return render_template("student/courses.html", active_page="courses", user=user, courses=courses)

# -------------------- ADMIN ROUTES --------------------
@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'student'")
    total_students = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM resumes")
    total_resumes = cursor.fetchone()[0]

    cursor.execute("SELECT AVG(ats_score) FROM resumes")
    avg_val = cursor.fetchone()[0]
    avg_ats = round(avg_val, 1) if avg_val is not None else 0

    cursor.execute("SELECT COUNT(*) FROM jobs WHERE is_active = 1")
    active_jobs = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM applications")
    total_apps = cursor.fetchone()[0]

    cursor.execute("SELECT name, email, target_role, status FROM users WHERE role = 'student' ORDER BY id DESC LIMIT 5")
    recent_students = [
        {
            "full_name": r[0],
            "email": r[1],
            "target_role": r[2] or "Software Developer",
            "status": r[3] or "Active"
        }
        for r in cursor.fetchall()
    ]

    cursor.execute("SELECT student_email, job_title, status FROM applications ORDER BY created_at DESC LIMIT 5")
    recent_logs = [
        {
            "user_email": r[0],
            "action": f"Applied to {r[1]}",
            "status": "Success"
        }
        for r in cursor.fetchall()
    ]
    conn.close()

    return render_template(
        "admin/dashboard.html",
        active_page="admin_dashboard",
        total_students=total_students,
        total_resumes=total_resumes,
        avg_ats=avg_ats,
        active_jobs=active_jobs,
        total_apps=total_apps,
        recent_students=recent_students,
        recent_logs=recent_logs
    )

@app.route("/admin/applications", methods=["GET", "POST"])
def admin_applications():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    if request.method == "POST":
        app_id = request.form.get("app_id")
        new_status = request.form.get("status", "Applied")
        if app_id:
            cursor.execute("UPDATE applications SET status = ? WHERE id = ?", (new_status, app_id))
            conn.commit()
            flash("Application status updated!", "success")

    cursor.execute("SELECT id, student_name, student_email, job_title, company, status, created_at FROM applications ORDER BY created_at DESC")
    applications = [
        {
            "id": r[0],
            "student_name": r[1],
            "student_email": r[2],
            "job_title": r[3],
            "company": r[4] or "Hiring Partner",
            "status": r[5],
            "applied_at": r[6]
        }
        for r in cursor.fetchall()
    ]
    conn.close()
    return render_template("admin/applications.html", active_page="admin_apps", applications=applications)

@app.route("/admin/manage-jobs", methods=["GET", "POST"])
def admin_jobs():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        company = request.form.get("company", "").strip()
        location = request.form.get("location", "Remote / India").strip()
        job_type = request.form.get("job_type") or request.form.get("type", "Full-Time")
        package = request.form.get("package") or request.form.get("salary", "Not Disclosed")
        required_skills = request.form.get("required_skills") or request.form.get("skills", "")
        description = request.form.get("description", "").strip()

        cursor.execute("""
            INSERT INTO jobs (title, company, location, type, skills, salary, description, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
        """, (title, company, location, job_type, required_skills, package, description))
        conn.commit()
        flash("Opportunity published successfully!", "success")

    cursor.execute("SELECT id, title, company, location, type, salary, skills, is_active FROM jobs ORDER BY created_at DESC")
    jobs = [
        {
            "id": r[0],
            "title": r[1],
            "company": r[2],
            "location": r[3],
            "job_type": r[4],
            "package": r[5] or "Not Disclosed",
            "required_skills": r[6] or "",
            "is_active": r[7] if r[7] is not None else 1
        }
        for r in cursor.fetchall()
    ]
    conn.close()
    return render_template("admin/manage_jobs.html", active_page="admin_jobs", jobs=jobs)

@app.route("/admin/toggle-job/<int:job_id>", methods=["POST"])
def admin_toggle_job(job_id):
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE jobs SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE id = ?", (job_id,))
    conn.commit()
    conn.close()
    flash("Job visibility updated!", "success")
    return redirect(url_for("admin_jobs"))

@app.route("/admin/delete-job/<int:job_id>", methods=["POST"])
def admin_delete_job(job_id):
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    conn.commit()
    conn.close()
    flash("Job listing deleted!", "success")
    return redirect(url_for("admin_jobs"))

@app.route("/admin/manage-courses", methods=["GET", "POST"])
def admin_manage_courses():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if request.method == "POST":
        cursor.execute("""
            INSERT INTO courses (title, category, platform, course_link, description)
            VALUES (?, ?, ?, ?, ?)
        """, (
            request.form.get("title", "").strip(),
            request.form.get("category", "").strip(),
            request.form.get("platform", "").strip(),
            request.form.get("course_link", "").strip(),
            request.form.get("description", "").strip()
        ))
        conn.commit()
        flash("Course added successfully!", "success")
        return redirect(url_for("admin_manage_courses"))

    cursor.execute("SELECT * FROM courses ORDER BY id DESC")
    courses = cursor.fetchall()
    conn.close()
    return render_template("admin/manage_courses.html", active_page="admin_courses", courses=courses)

@app.route("/admin/delete-course/<int:course_id>")
def admin_delete_course(course_id):
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    conn.commit()
    conn.close()
    flash("Course deleted!", "success")
    return redirect(url_for("admin_manage_courses"))

@app.route("/admin/manage-users")
def admin_users():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.name, u.email, u.college, u.target_role, u.status,
               COUNT(r.id) as resume_count,
               COALESCE(MAX(r.ats_score), 0) as best_ats
        FROM users u
        LEFT JOIN resumes r ON u.email = r.student_email
        WHERE u.role = 'student'
        GROUP BY u.id
        ORDER BY u.id DESC
    """)
    students = [
        {
            "id": row[0],
            "full_name": row[1],
            "email": row[2],
            "college": row[3] or "Your College / University",
            "target_role": row[4] or "Software Developer",
            "status": row[5] or "Active",
            "resume_count": row[6],
            "best_ats": row[7]
        }
        for row in cursor.fetchall()
    ]
    conn.close()
    return render_template("admin/manage_users.html", active_page="admin_users", students=students)

@app.route("/admin/toggle-user/<int:user_id>", methods=["POST"])
def admin_toggle_user(user_id):
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET status = CASE WHEN status = 'Active' THEN 'Suspended' ELSE 'Active' END WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    flash("Student account status updated!", "success")
    return redirect(url_for("admin_users"))

@app.route("/admin/security-logs")
def admin_logs():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))
    return render_template("admin/security_logs.html", active_page="admin_logs")

@app.route("/admin/add-job", methods=["POST"])
def add_job():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    title = request.form.get("title")
    company = request.form.get("company")
    location = request.form.get("location")
    job_type = request.form.get("job_type") or request.form.get("type", "Full-Time")
    skills = request.form.get("required_skills") or request.form.get("skills", "")
    salary = request.form.get("package") or request.form.get("salary", "")
    description = request.form.get("description", "")
    apply_link = request.form.get("apply_link", "")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO jobs (title, company, location, type, skills, salary, description, apply_link, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
    """, (title, company, location, job_type, skills, salary, description, apply_link))
    conn.commit()
    conn.close()

    flash("Job / Internship posted successfully!", "success")
    return redirect(url_for("admin_jobs"))

@app.route("/test-jsearch")
def test_jsearch():
    api_key = os.environ.get("RAPIDAPI_KEY")
    if not api_key:
        return "ERROR: RAPIDAPI_KEY Render Environment Variables lo kanipinchadam ledu!"

    url = "https://jsearch.p.rapidapi.com/search-v2"
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": "jsearch.p.rapidapi.com"
    }
    params = {"query": "Python developer jobs India", "page": "1", "num_pages": "1", "country": "in"}

    try:
        r = requests.get(url, headers=headers, params=params, timeout=15)
        return f"Status: {r.status_code}<br><br>Response: {r.text[:600]}"
    except Exception as e:
        return f"Exception Error: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
