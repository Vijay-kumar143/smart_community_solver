# Smart Community Problem Solver – AI Powered Web Application

A full-stack, AI-assisted civic issue reporting and community complaint management platform built with **Python, Flask, MySQL, SQLAlchemy, Scikit-learn, Bootstrap 5, Chart.js, and Leaflet.js (OpenStreetMap)**.

---

## 1. Problem Statement

Local residents frequently encounter civic problems—such as road potholes, uncollected garbage, water pipeline leaks, overflowing drains, and broken streetlights—yet lack a unified, transparent platform to report them with photographic proof and exact map coordinates. Meanwhile, municipal administrators struggle with manual categorization, duplicate reports in the same locality, and prioritizing urgent safety hazards.

## 2. Project Objectives

- Enable citizens to register, log in securely, submit geo-tagged problem reports with image evidence, and track resolution progress in real time.
- Assist municipal administrators with a dedicated portal to filter, inspect, prioritize, update, and analyze complaints on an interactive map.
- Integrate working Scikit-learn NLP models for complaint category classification, priority prediction assistance, and area-aware duplicate detection.
- Maintain a complete audit trail (`status_history`) and citizen notifications (`notifications`) in MySQL.

---

## 3. Features

### Citizen (User) Module
- Registration & secure login/logout (Werkzeug password hashing + CSRF protection)
- Personal Dashboard with real database metrics (Total, Pending, In Progress, Resolved) and unread notifications
- Report a Problem form with:
  - Title, description, category, date & time observed, location text
  - Interactive **Leaflet + OpenStreetMap** click-to-pin & browser geolocation
  - Strict image validation (**JPG, JPEG, PNG** only, max **5 MB**, verified with Pillow)
  - Live AI category & priority suggestions while typing
  - Live non-blocking nearby duplicate complaint warning
- Search & filter **My Complaints**, inspect full **Complaint Details** & chronological status timeline
- **Edit Profile** and change password

### Administrator Module
- Separate secure Admin Login (`/admin/login`) with strict role-based access control
- Admin Dashboard with 6 real-time KPI cards (Total Users, Total Reports, Pending, In Progress, Resolved, High Priority) and an interactive map displaying color-coded complaint pins
- Search & filter complaints by keyword, category, priority, or status
- Inspect citizen details, evidence photo, AI prediction metadata, and update status (`Pending`, `In Progress`, `Resolved`, `Rejected`), assign final priority, and add admin remarks
- Automatic recording of every status transition in `status_history` and instant citizen notification
- Delete spam/test complaints with confirmation modal
- **Analytics & AI Evaluation** page with Chart.js visualizations and transparent Scikit-learn metrics

### AI / Machine Learning Module (`ai/`)
1. **AI Complaint Classification (`ai/classifier.py`)**: Word + character n-gram `TfidfVectorizer` paired with balanced `LogisticRegression` trained on `ai/dataset.csv` (210 labeled samples across 7 categories).
2. **AI Priority Prediction (`ai/priority_predictor.py`)**: Hybrid system combining a trained Scikit-learn TF-IDF + `LogisticRegression` priority classifier (`High` / `Medium` / `Low`) with transparent safety-keyword checks (e.g., `live wire`, `sparking`, `burst`, `open manhole`, `school`, `hospital`). Clearly presented as an **assistance tool**—administrators make the final priority decision.
3. **Duplicate Complaint Detection (`ai/duplicate_detector.py`)**: Uses `TfidfVectorizer` + `cosine_similarity` combined with Haversine distance (`<= 0.75 km`) and location token overlap to display a non-blocking warning when similar reports exist in the same area.

#### Documented AI Limitations
- Trained on a compact 210-sample domain dataset (`ai/dataset.csv`); unseen slang or ambiguous wording can lower confidence.
- TF-IDF captures lexical n-grams rather than deep contextual semantics.
- Priority labels in short text descriptions often depend on real-world surroundings that only a human administrator can verify.

---

## 4. Technology Stack

- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5.3, Bootstrap Icons, Chart.js 4, Leaflet.js + OpenStreetMap
- **Backend:** Python 3, Flask 3, Flask-WTF (CSRF), Werkzeug Security
- **Database:** MySQL 8, SQLAlchemy 2 ORM, PyMySQL
- **AI / ML:** Scikit-learn, NumPy, Joblib
- **Image Validation & Testing:** Pillow, Pytest

---

## 5. Architecture & Folder Structure

```text
smart_community_solver/
├── app.py                     # Flask app factory, CSRF, context processors, error handlers
├── config.py                  # Environment-driven MySQL, upload, and security settings
├── database.py                # SQLAlchemy instance
├── requirements.txt           # Python dependencies
├── .env.example               # Template for secrets & MySQL credentials
├── README.md                  # Project documentation
├── models/
│   ├── user.py                # users table
│   ├── admin.py               # admins table
│   ├── complaint.py           # categories, complaints, status_history tables
│   └── notification.py        # notifications table
├── routes/
│   ├── auth.py                # Home, register, user login/logout, admin login/logout
│   ├── user.py                # User dashboard, profile edit, notification read APIs
│   ├── complaints.py          # Report form, my complaints, details, AI & REST APIs
│   ├── admin.py               # Admin dashboard, manage queue, users, analytics
│   └── utils.py               # Auth decorators, input validation, Pillow image upload
├── ai/
│   ├── dataset.csv            # Labeled training dataset (210 samples, 7 categories)
│   ├── train_model.py         # Training + 5-fold CV + evaluation script
│   ├── classifier.py          # Complaint category predictor
│   ├── priority_predictor.py  # Hybrid ML + safety-rule priority predictor
│   ├── duplicate_detector.py  # TF-IDF cosine similarity + Haversine area detector
│   └── saved_models/          # Persisted .joblib pipelines & model_metrics.json
├── templates/                 # Responsive Jinja2 + Bootstrap 5 HTML pages
├── static/
│   ├── css/style.css          # Dark Blue / White / Green / Light Gray theme
│   ├── js/main.js             # Map, preview, live AI fetch, duplicate check, loaders
│   └── uploads/               # Validated user-uploaded JPG/PNG evidence photos
├── scripts/
│   ├── init_db.py             # Creates MySQL database, tables, and 7 categories
│   └── seed_data.py           # Seeds default admin, demo users, sample images & reports
└── tests/
    ├── conftest.py            # Isolated pytest app & CSRF helpers
    ├── test_ai.py             # AI classifier, priority, and duplicate tests
    ├── test_auth.py           # Registration, login, RBAC, profile tests
    └── test_complaints.py     # Submission, upload security, isolation, admin workflow
```

---

## 6. Database Setup (MySQL)

1. Ensure **MySQL Server 8.0** is installed and running on Windows (`localhost:3306`).
2. Copy `.env.example` to `.env` inside `smart_community_solver\`:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Open `.env` and set your `SECRET_KEY`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME=smart_community_db`.
   - You can generate a secure `SECRET_KEY` with:
     ```powershell
     .\venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
     ```
4. The `scripts\init_db.py` script will automatically execute `CREATE DATABASE IF NOT EXISTS smart_community_db` and create all 6 tables (`users`, `admins`, `categories`, `complaints`, `status_history`, `notifications`).

---

## 7. Installation Instructions (Windows PowerShell)

```powershell
# 1. Navigate into the project directory
cd "smart_community_solver"

# 2. Create a Python virtual environment (if not already created)
python -m venv venv

# 3. Activate the virtual environment
.\venv\Scripts\Activate.ps1

# 4. Install dependencies
pip install -r requirements.txt

# 5. Create your .env file from .env.example and configure MySQL credentials
Copy-Item .env.example .env
```

---

## 8. Train the AI Model

```powershell
.\venv\Scripts\python.exe ai\train_model.py
```

This trains both the **Category Classifier** and **Priority Classifier**, runs stratified holdout + 5-fold cross-validation, and writes the `.joblib` models and `model_metrics.json` to `ai\saved_models\`.

---

## 9. Initialize & Seed the Database

```powershell
# Initialize database tables and 7 default categories
.\venv\Scripts\python.exe scripts\init_db.py

# Seed default admin, 2 demo citizen accounts, sample PNGs, and 5 realistic complaints
.\venv\Scripts\python.exe scripts\seed_data.py
```

---

## 10. Run the Application

```powershell
.\venv\Scripts\python.exe app.py
```

Then open your browser and visit:
- **Home Page:** `http://127.0.0.1:5000/`
- **Citizen Login:** `http://127.0.0.1:5000/login`
  - Seeded demo citizens: `priya@example.com` or `rahul@example.com` (Password: `Citizen@123`)
- **Admin Portal:** `http://127.0.0.1:5000/admin/login`
  - Default seeded admin: `admin` (Password from `DEFAULT_ADMIN_PASSWORD` in `.env`, or `Admin@12345` if left at default—change in production!)

---

## 11. Running Automated Tests

```powershell
.\venv\Scripts\python.exe -m pytest tests -v
```

> Note: Automated tests use an isolated in-memory SQLite test configuration (`TestConfig`) so they never overwrite your live MySQL `smart_community_db` data.

---

## 12. Future Enhancements

- Email/SMS alerts via SMTP or Twilio when complaint status changes
- Automated image classification / pothole detection using a Vision CNN
- Department-level sub-admin routing (Public Works, Sanitation, Water Board, Electrical)
- Exportable PDF/CSV municipal compliance reports

