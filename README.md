# 🏠 SATYA ELITE PG Management System

SATYA ELITE is a modern, full-stack PG (Paying Guest) and hostel management system designed to simplify operations for accommodation managers and provide a seamless digital portal for tenants. 

It features both a **Web-based Portal** (Flask) and a **Terminal-based Command Line Interface** (CLI) to manage rooms, track payments, log maintenance issues, and broadcast notices.

---

## ✨ Key Features

### 👤 Admin Features
* **Interactive Dashboard:** Get a bird's-eye view of key stats—total/vacant rooms, active tenants, pending payments, total revenue, open maintenance tickets, and new user inquiries.
* **Tenant Management:** Register new tenants, assign rooms, update tenant profiles, manage security deposits, and handle departures.
* **Room Management:** Add, edit, and track room details including AC status, rent, floor, and occupancy status.
* **Rent & Billing:** Automate rent generation for any month, track payment statuses (Paid, Pending, Overdue), and log manual cash or digital payments.
* **PDF Invoice Generator:** Generate and download professional billing receipts and invoices as PDFs automatically.
* **Maintenance Tracker:** View issues submitted by tenants and change status to resolved.

### 🔑 Tenant Portal
* **Personal Dashboard:** View current room details, monthly rent dues, and payment histories.
* **Online Payments:** Simulate rent payments instantly.
* **Maintenance Request Form:** Submit maintenance requests (like plumbing or AC issues) with priority levels.
* **Feedback System:** Submit ratings and reviews to the administration.
* **Notice Board:** Read official announcements and rules broadcast by the landlord.

---

## 🛠️ Technology Stack
* **Backend:** Python 3, SQLite (database queries with foreign key constraints)
* **Frontend:** HTML5, CSS3, Jinja2 Templates (fully responsive layout)
* **Packages:** Flask, fpdf (for PDF receipt generation), Gunicorn (for production serving)

---

## 🚀 How to Run Locally

### 1. Install Dependencies
Make sure you have Python installed, then install the required libraries:
```bash
pip install -r requirements.txt
```

### 2. Run the Web Application
Launch the Flask development server:
```bash
python web_app.py
```
Open your browser and navigate to **`http://127.0.0.1:8000`**.

### 3. Run the CLI Application
Launch the interactive command line console interface:
```bash
python main.py
```

---

## 🔒 Credentials for Testing
* **Admin Login:**
  * **Password:** `admin123`
* **Demo Tenant Login:**
  * **Phone Number:** `9876543210`
  * **Password:** `pass123`
