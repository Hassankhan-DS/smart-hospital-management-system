import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from datetime import datetime

DB_NAME = "hospital.db"
TOTAL_BEDS = 20
DOCTORS = [
    ("Dr. Ahmed", "General Physician"),
    ("Dr. Sara", "Cardiologist"),
    ("Dr. Ali", "Neurologist"),
    ("Dr. Hassan", "Pediatrician"),
    ("Dr. Fatima", "General Physician"),
]

NAVY = "#173B73"
BLUE = "#2563EB"
GREEN = "#159947"
RED = "#DC2626"
ORANGE = "#EA580C"
BG = "#F1F5F9"
WHITE = "#FFFFFF"
TEXT = "#263449"


def connect_db():
    return sqlite3.connect(DB_NAME)


def create_database():
    """Create tables and safely upgrade databases made by the earlier version."""
    with connect_db() as conn:
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            symptoms TEXT NOT NULL,
            priority TEXT NOT NULL,
            doctor TEXT NOT NULL,
            bed_status TEXT NOT NULL,
            status TEXT NOT NULL,
            registered_at TEXT NOT NULL
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            specialty TEXT NOT NULL,
            phone TEXT DEFAULT ''
        )""")
        cur.execute("PRAGMA table_info(patients)")
        columns = [row[1] for row in cur.fetchall()]
        if "bed_number" not in columns:
            cur.execute("ALTER TABLE patients ADD COLUMN bed_number INTEGER")
        for name, specialty in DOCTORS:
            cur.execute("INSERT OR IGNORE INTO doctors(name, specialty) VALUES (?, ?)", (name, specialty))

        # Give existing active patients with an assigned bed a bed number.
        cur.execute("""SELECT id FROM patients
                       WHERE status='Active' AND bed_status='Assigned' AND bed_number IS NULL
                       ORDER BY id LIMIT ?""", (TOTAL_BEDS,))
        for bed_number, (patient_id,) in enumerate(cur.fetchall(), start=1):
            cur.execute("UPDATE patients SET bed_number=? WHERE id=?", (bed_number, patient_id))


def get_doctors():
    with connect_db() as conn:
        return conn.execute("SELECT name, specialty FROM doctors ORDER BY name").fetchall()


def get_available_bed_number():
    with connect_db() as conn:
        occupied = {r[0] for r in conn.execute(
            "SELECT bed_number FROM patients WHERE status='Active' AND bed_number IS NOT NULL"
        ).fetchall()}
    for number in range(1, TOTAL_BEDS + 1):
        if number not in occupied:
            return number
    return None


def get_patients(keyword=""):
    query = """SELECT id,name,age,gender,symptoms,priority,doctor,bed_status,status,registered_at,bed_number
               FROM patients"""
    params = ()
    if keyword:
        query += " WHERE CAST(id AS TEXT)=? OR name LIKE ? OR symptoms LIKE ?"
        params = (keyword, f"%{keyword}%", f"%{keyword}%")
    query += " ORDER BY CASE priority WHEN 'Emergency' THEN 1 WHEN 'Urgent' THEN 2 ELSE 3 END, id DESC"
    with connect_db() as conn:
        return conn.execute(query, params).fetchall()


def clear_form():
    for widget in (name_entry, age_entry, symptoms_entry):
        widget.delete(0, tk.END)
    gender_box.set("")
    priority_box.set("")
    doctor_box.set("")
    selected_patient_id.set("")
    form_heading.config(text="Patient Registration")
    save_button.config(text="REGISTER PATIENT", command=register_patient)


def refresh_doctor_choices():
    doctor_box["values"] = [f"{name} - {specialty}" for name, specialty in get_doctors()]


def doctor_name_from_choice(choice):
    return choice.split(" - ", 1)[0].strip()


def validate_form():
    name = name_entry.get().strip()
    age_text = age_entry.get().strip()
    gender = gender_box.get().strip()
    symptoms = symptoms_entry.get().strip()
    priority = priority_box.get().strip()
    doctor_choice = doctor_box.get().strip()
    if not all((name, age_text, gender, symptoms, priority, doctor_choice)):
        messagebox.showerror("Missing information", "Please complete all patient fields.")
        return None
    try:
        age = int(age_text)
        if not 0 <= age <= 120:
            raise ValueError
    except ValueError:
        messagebox.showerror("Invalid age", "Enter a whole-number age from 0 to 120.")
        return None
    return name, age, gender, symptoms, priority, doctor_name_from_choice(doctor_choice)


def register_patient():
    values = validate_form()
    if not values:
        return
    name, age, gender, symptoms, priority, doctor = values
    bed_number = get_available_bed_number()
    bed_status = "Assigned" if bed_number is not None else "Unavailable"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connect_db() as conn:
        cur = conn.execute("""INSERT INTO patients
            (name,age,gender,symptoms,priority,doctor,bed_status,status,registered_at,bed_number)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (name, age, gender, symptoms, priority, doctor, bed_status, "Active", now, bed_number))
        patient_id = cur.lastrowid
    clear_form()
    refresh_all()
    if priority == "Emergency":
        messagebox.showwarning("Emergency alert", f"Emergency patient registered.\nPatient ID: {patient_id}\nAssigned doctor: {doctor}\nPlease alert qualified hospital staff.")
    elif bed_number is None:
        messagebox.showwarning("No bed available", f"Patient registered with ID {patient_id}, but all {TOTAL_BEDS} beds are occupied.")
    else:
        messagebox.showinfo("Registration successful", f"Patient ID: {patient_id}\nBed assigned: {bed_number}")


def load_selected_patient(_event=None):
    selected = patient_tree.selection()
    if not selected:
        return
    patient_id = int(selected[0])
    rows = get_patients()
    patient = next((p for p in rows if p[0] == patient_id), None)
    if not patient:
        return
    if patient[8] == "Discharged":
        clear_form()
        messagebox.showinfo("Discharged record", "This patient has been discharged. Their record is view-only.")
        return
    clear_form()
    selected_patient_id.set(str(patient_id))
    name_entry.insert(0, patient[1])
    age_entry.insert(0, str(patient[2]))
    gender_box.set(patient[3])
    symptoms_entry.insert(0, patient[4])
    priority_box.set(patient[5])
    doctor_box.set(next((f"{n} - {s}" for n, s in get_doctors() if n == patient[6]), patient[6]))
    form_heading.config(text=f"Edit Patient #{patient_id}")
    save_button.config(text="SAVE CHANGES", command=update_patient)


def update_patient():
    patient_id = selected_patient_id.get()
    if not patient_id:
        messagebox.showwarning("Select patient", "Select a patient record in the table first.")
        return
    values = validate_form()
    if not values:
        return
    name, age, gender, symptoms, priority, doctor = values
    with connect_db() as conn:
        conn.execute("""UPDATE patients SET name=?,age=?,gender=?,symptoms=?,priority=?,doctor=?
                        WHERE id=? AND status='Active'""",
                     (name, age, gender, symptoms, priority, doctor, int(patient_id)))
    clear_form()
    refresh_all()
    messagebox.showinfo("Updated", "Patient details have been updated.")


def discharge_patient():
    selected = patient_tree.selection()
    if not selected:
        messagebox.showwarning("Select patient", "Select a patient record first.")
        return
    patient_id = int(selected[0])
    with connect_db() as conn:
        row = conn.execute("SELECT status FROM patients WHERE id=?", (patient_id,)).fetchone()
        if not row or row[0] == "Discharged":
            messagebox.showinfo("Already discharged", "This patient is already discharged.")
            return
        if not messagebox.askyesno("Confirm discharge", f"Discharge patient #{patient_id} and release their bed?"):
            return
        conn.execute("UPDATE patients SET status='Discharged', bed_status=CASE WHEN bed_number IS NOT NULL THEN 'Released' ELSE bed_status END, bed_number=NULL WHERE id=?", (patient_id,))
    refresh_all()
    messagebox.showinfo("Discharged", "Patient discharged and bed released successfully.")


def search_patient():
    keyword = search_entry.get().strip()
    display_patients(get_patients(keyword))


def display_patients(records=None):
    for item in patient_tree.get_children():
        patient_tree.delete(item)
    records = get_patients() if records is None else records
    for p in records:
        bed = f"Bed {p[10]}" if p[10] else p[7]
        tag = "Discharged" if p[8] == "Discharged" else p[5]
        patient_tree.insert("", tk.END, iid=str(p[0]), values=(p[0],p[1],p[2],p[3],p[4],p[5],p[6],bed,p[8],p[9]), tags=(tag,))


def update_dashboard():
    with connect_db() as conn:
        active = conn.execute("SELECT COUNT(*) FROM patients WHERE status='Active'").fetchone()[0]
        emergency = conn.execute("SELECT COUNT(*) FROM patients WHERE status='Active' AND priority='Emergency'").fetchone()[0]
        discharged = conn.execute("SELECT COUNT(*) FROM patients WHERE status='Discharged'").fetchone()[0]
        assigned = conn.execute("SELECT COUNT(*) FROM patients WHERE status='Active' AND bed_number IS NOT NULL").fetchone()[0]
        recent = conn.execute("SELECT id,name,priority,doctor,status FROM patients ORDER BY id DESC LIMIT 8").fetchall()
    active_label.config(text=str(active))
    emergency_label.config(text=str(emergency))
    beds_label.config(text=str(TOTAL_BEDS-assigned))
    discharged_label.config(text=str(discharged))
    for item in recent_tree.get_children():
        recent_tree.delete(item)
    for row in recent:
        recent_tree.insert("", tk.END, values=row)
    draw_priority_chart()


def draw_priority_chart():
    chart.delete("all")
    with connect_db() as conn:
        values = [conn.execute("SELECT COUNT(*) FROM patients WHERE status='Active' AND priority=?", (p,)).fetchone()[0] for p in ("Emergency", "Urgent", "Normal")]
    labels = [("Emergency", RED), ("Urgent", ORANGE), ("Normal", GREEN)]
    width = max(chart.winfo_width(), 360)
    chart.create_text(12, 12, text="Active patients by priority", anchor="nw", fill=NAVY, font=("Arial", 12, "bold"))
    max_value = max(values + [1])
    for i, ((label, color), value) in enumerate(zip(labels, values)):
        y = 52 + i * 43
        chart.create_text(12, y+10, text=label, anchor="w", fill=TEXT, font=("Arial", 10))
        x0, x1 = 105, width - 45
        chart.create_rectangle(x0, y, x1, y+22, fill="#E2E8F0", outline="")
        bar_end = x0 + (x1-x0) * value / max_value
        if value:
            chart.create_rectangle(x0, y, bar_end, y+22, fill=color, outline="")
        chart.create_text(width-25, y+11, text=str(value), anchor="e", fill=TEXT, font=("Arial", 10, "bold"))


def refresh_beds():
    for widget in beds_grid.winfo_children():
        widget.destroy()
    with connect_db() as conn:
        occupied = {r[0]: r[1] for r in conn.execute("SELECT bed_number,name FROM patients WHERE status='Active' AND bed_number IS NOT NULL").fetchall()}
    for number in range(1, TOTAL_BEDS+1):
        is_used = number in occupied
        color = RED if is_used else GREEN
        tile = tk.Frame(beds_grid, bg=color, padx=12, pady=12)
        tile.grid(row=(number-1)//5, column=(number-1)%5, padx=8, pady=8, sticky="nsew")
        tk.Label(tile, text=f"BED {number}", bg=color, fg=WHITE, font=("Arial", 11, "bold")).pack()
        tk.Label(tile, text=occupied.get(number, "Available"), bg=color, fg=WHITE, font=("Arial", 9)).pack(pady=(4,0))
    for c in range(5):
        beds_grid.columnconfigure(c, weight=1)


def refresh_doctors_table():
    for item in doctors_tree.get_children():
        doctors_tree.delete(item)
    with connect_db() as conn:
        rows = conn.execute("SELECT id,name,specialty,phone FROM doctors ORDER BY name").fetchall()
    for row in rows:
        doctors_tree.insert("", tk.END, iid=str(row[0]), values=row)
    refresh_doctor_choices()


def add_doctor():
    name, specialty, phone = doctor_name_entry.get().strip(), specialty_entry.get().strip(), phone_entry.get().strip()
    if not name or not specialty:
        messagebox.showerror("Missing information", "Enter doctor name and specialty.")
        return
    try:
        with connect_db() as conn:
            conn.execute("INSERT INTO doctors(name,specialty,phone) VALUES (?,?,?)", (name,specialty,phone))
    except sqlite3.IntegrityError:
        messagebox.showerror("Duplicate doctor", "A doctor with this name already exists.")
        return
    doctor_name_entry.delete(0, tk.END)
    specialty_entry.delete(0, tk.END)
    phone_entry.delete(0, tk.END)
    refresh_doctors_table()
    messagebox.showinfo("Added", "Doctor added successfully.")


def delete_doctor():
    selected = doctors_tree.selection()
    if not selected:
        messagebox.showwarning("Select doctor", "Select a doctor from the list first.")
        return
    doctor_id = int(selected[0])
    doctor_name = doctors_tree.item(selected[0], "values")[1]
    with connect_db() as conn:
        used = conn.execute("SELECT COUNT(*) FROM patients WHERE doctor=? AND status='Active'", (doctor_name,)).fetchone()[0]
        if used:
            messagebox.showwarning("Doctor assigned", "This doctor has active patients. Reassign those patients before removing the doctor.")
            return
        if not messagebox.askyesno("Remove doctor", f"Remove {doctor_name} from the doctor list?"):
            return
        conn.execute("DELETE FROM doctors WHERE id=?", (doctor_id,))
    refresh_doctors_table()


def refresh_all():
    display_patients()
    update_dashboard()
    refresh_beds()
    refresh_doctors_table()


# -------------------- UI --------------------
root = tk.Tk()
root.title("Smart Hospital Management System")
root.geometry("1450x850")
root.minsize(1120, 700)
root.configure(bg=BG)

style = ttk.Style()
style.theme_use("clam")
style.configure("TNotebook", background=BG, borderwidth=0)
style.configure("TNotebook.Tab", padding=(18, 10), font=("Arial", 10, "bold"))
style.configure("Treeview", background=WHITE, foreground=TEXT, rowheight=29, font=("Arial", 9))
style.configure("Treeview.Heading", background=NAVY, foreground=WHITE, font=("Arial", 9, "bold"), padding=7)
style.map("Treeview", background=[("selected", "#BFDBFE")], foreground=[("selected", NAVY)])

header = tk.Frame(root, bg=NAVY, height=78)
header.pack(fill="x")
header.pack_propagate(False)
tk.Label(header, text="SMART HOSPITAL MANAGEMENT SYSTEM", bg=NAVY, fg=WHITE, font=("Arial", 20, "bold")).pack(pady=(12,2))
tk.Label(header, text="Patient Records  |  Doctor Management  |  Bed Allocation  |  Hospital Overview", bg=NAVY, fg="#DBEAFE", font=("Arial", 10)).pack()

notebook = ttk.Notebook(root)
notebook.pack(fill="both", expand=True, padx=12, pady=12)
dashboard_tab = tk.Frame(notebook, bg=BG)
patients_tab = tk.Frame(notebook, bg=BG)
doctors_tab = tk.Frame(notebook, bg=BG)
beds_tab = tk.Frame(notebook, bg=BG)
notebook.add(dashboard_tab, text="Dashboard")
notebook.add(patients_tab, text="Patient Management")
notebook.add(doctors_tab, text="Doctor Management")
notebook.add(beds_tab, text="Bed Management")

# Dashboard

tk.Label(dashboard_tab, text="Hospital Overview", bg=BG, fg=NAVY, font=("Arial", 19, "bold")).pack(anchor="w", padx=20, pady=(15,10))
cards = tk.Frame(dashboard_tab, bg=BG)
cards.pack(fill="x", padx=12)

def make_card(parent, title, color):
    frame = tk.Frame(parent, bg=color, padx=10, pady=15)
    frame.pack(side="left", fill="both", expand=True, padx=7)
    tk.Label(frame, text=title, bg=color, fg=WHITE, font=("Arial", 10, "bold")).pack()
    value = tk.Label(frame, text="0", bg=color, fg=WHITE, font=("Arial", 25, "bold"))
    value.pack(pady=(7,2))
    return value

active_label = make_card(cards, "Active Patients", BLUE)
emergency_label = make_card(cards, "Emergency Cases", RED)
beds_label = make_card(cards, "Available Beds", GREEN)
discharged_label = make_card(cards, "Discharged", ORANGE)

lower = tk.Frame(dashboard_tab, bg=BG)
lower.pack(fill="both", expand=True, padx=20, pady=15)
recent_box = tk.LabelFrame(lower, text="Recent Patient Records", bg=WHITE, fg=NAVY, font=("Arial", 11, "bold"), padx=8, pady=8)
recent_box.pack(side="left", fill="both", expand=True, padx=(0,10))
recent_cols = ("ID", "Name", "Priority", "Doctor", "Status")
recent_tree = ttk.Treeview(recent_box, columns=recent_cols, show="headings", height=10)
for col in recent_cols:
    recent_tree.heading(col, text=col)
    recent_tree.column(col, width=110, anchor="center")
recent_tree.pack(fill="both", expand=True)
chart_box = tk.LabelFrame(lower, text="Patient Priority Overview", bg=WHITE, fg=NAVY, font=("Arial", 11, "bold"), padx=8, pady=8)
chart_box.pack(side="left", fill="both", expand=True, padx=(10,0))
chart = tk.Canvas(chart_box, bg=WHITE, height=220, highlightthickness=0)
chart.pack(fill="both", expand=True)
chart.bind("<Configure>", lambda _e: draw_priority_chart())

# Patient management
patient_content = tk.Frame(patients_tab, bg=BG)
patient_content.pack(fill="both", expand=True, padx=10, pady=10)
form_frame = tk.LabelFrame(patient_content, text="Patient Details", bg=WHITE, fg=NAVY, font=("Arial", 11, "bold"), padx=12, pady=12)
form_frame.pack(side="left", fill="y", padx=(0,10))
form_heading = tk.Label(form_frame, text="Patient Registration", bg=WHITE, fg=NAVY, font=("Arial", 12, "bold"))
form_heading.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0,8))

def form_label(text, row):
    tk.Label(form_frame, text=text, bg=WHITE, fg=TEXT, font=("Arial", 9, "bold")).grid(row=row, column=0, sticky="w", pady=7)

def form_entry(row):
    entry = ttk.Entry(form_frame, width=25)
    entry.grid(row=row, column=1, padx=7, pady=7)
    return entry

form_label("Patient Name",1); name_entry = form_entry(1)
form_label("Patient Age",2); age_entry = form_entry(2)
form_label("Gender",3); gender_box = ttk.Combobox(form_frame, values=["Male","Female","Other"], state="readonly", width=22); gender_box.grid(row=3,column=1,padx=7,pady=7)
form_label("Symptoms",4); symptoms_entry = form_entry(4)
form_label("Priority",5); priority_box = ttk.Combobox(form_frame, values=["Emergency","Urgent","Normal"], state="readonly", width=22); priority_box.grid(row=5,column=1,padx=7,pady=7)
form_label("Assign Doctor",6); doctor_box = ttk.Combobox(form_frame, state="readonly", width=22); doctor_box.grid(row=6,column=1,padx=7,pady=7)
selected_patient_id = tk.StringVar(value="")
save_button = tk.Button(form_frame, text="REGISTER PATIENT", command=register_patient, bg=GREEN, fg=WHITE, relief="flat", font=("Arial",9,"bold"), padx=10, pady=10, cursor="hand2")
save_button.grid(row=7,column=0,columnspan=2,sticky="ew",pady=(15,6))
tk.Button(form_frame, text="CLEAR / NEW PATIENT", command=clear_form, bg="#64748B", fg=WHITE, relief="flat", font=("Arial",9,"bold"), pady=9).grid(row=8,column=0,columnspan=2,sticky="ew",pady=4)
tk.Label(form_frame, text="Tip: Select a patient row to edit details.", bg=WHITE, fg="#64748B", font=("Arial",8), wraplength=230).grid(row=9,column=0,columnspan=2,sticky="w",pady=(12,0))

records_frame = tk.LabelFrame(patient_content, text="Patient Records (select a row to edit)", bg=WHITE, fg=NAVY, font=("Arial", 11, "bold"), padx=8, pady=8)
records_frame.pack(side="left", fill="both", expand=True)
search_frame = tk.Frame(records_frame, bg=WHITE); search_frame.pack(fill="x", pady=(0,8))
search_entry = ttk.Entry(search_frame, width=28); search_entry.pack(side="left", padx=4)
tk.Button(search_frame, text="SEARCH", command=search_patient, bg=BLUE, fg=WHITE, relief="flat", padx=12, pady=5).pack(side="left", padx=4)
tk.Button(search_frame, text="SHOW ALL / REFRESH", command=lambda: (search_entry.delete(0,tk.END),refresh_all()), bg=GREEN, fg=WHITE, relief="flat", padx=10, pady=5).pack(side="left", padx=4)
columns = ("ID","Name","Age","Gender","Symptoms","Priority","Doctor","Bed","Status","Registered")
table_wrap = tk.Frame(records_frame, bg=WHITE); table_wrap.pack(fill="both", expand=True)
patient_tree = ttk.Treeview(table_wrap, columns=columns, show="headings", height=16)
for col in columns:
    patient_tree.heading(col, text=col)
    patient_tree.column(col, width=105, minwidth=75, anchor="center")
patient_tree.column("ID",width=45); patient_tree.column("Name",width=115); patient_tree.column("Symptoms",width=130); patient_tree.column("Doctor",width=135); patient_tree.column("Registered",width=145)
ys = ttk.Scrollbar(table_wrap, orient="vertical", command=patient_tree.yview)
xs = ttk.Scrollbar(table_wrap, orient="horizontal", command=patient_tree.xview)
patient_tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
patient_tree.grid(row=0,column=0,sticky="nsew"); ys.grid(row=0,column=1,sticky="ns"); xs.grid(row=1,column=0,sticky="ew")
table_wrap.rowconfigure(0,weight=1); table_wrap.columnconfigure(0,weight=1)
patient_tree.tag_configure("Emergency",foreground=RED); patient_tree.tag_configure("Urgent",foreground=ORANGE); patient_tree.tag_configure("Normal",foreground=GREEN); patient_tree.tag_configure("Discharged",foreground="#64748B")
patient_tree.bind("<<TreeviewSelect>>", load_selected_patient)
actions = tk.Frame(records_frame, bg=WHITE); actions.pack(fill="x", pady=(8,0))
tk.Button(actions, text="DISCHARGE SELECTED", command=discharge_patient, bg=RED, fg=WHITE, relief="flat", font=("Arial",9,"bold"), padx=12, pady=8).pack(side="left", padx=4)
tk.Label(actions, text="Discharging a patient releases their assigned bed.", bg=WHITE, fg="#64748B", font=("Arial",8)).pack(side="left", padx=8)

# Doctor management

tk.Label(doctors_tab, text="Doctor Directory", bg=BG, fg=NAVY, font=("Arial",18,"bold")).pack(anchor="w", padx=20, pady=15)
doc_form = tk.LabelFrame(doctors_tab, text="Add Doctor", bg=WHITE, fg=NAVY, padx=12, pady=12)
doc_form.pack(fill="x", padx=20, pady=5)
tk.Label(doc_form,text="Doctor Name",bg=WHITE).grid(row=0,column=0,padx=5,pady=5); doctor_name_entry=ttk.Entry(doc_form,width=25); doctor_name_entry.grid(row=0,column=1,padx=5,pady=5)
tk.Label(doc_form,text="Specialty",bg=WHITE).grid(row=0,column=2,padx=5,pady=5); specialty_entry=ttk.Entry(doc_form,width=25); specialty_entry.grid(row=0,column=3,padx=5,pady=5)
tk.Label(doc_form,text="Phone (optional)",bg=WHITE).grid(row=0,column=4,padx=5,pady=5); phone_entry=ttk.Entry(doc_form,width=20); phone_entry.grid(row=0,column=5,padx=5,pady=5)
tk.Button(doc_form,text="ADD DOCTOR",command=add_doctor,bg=GREEN,fg=WHITE,relief="flat",padx=12,pady=7).grid(row=0,column=6,padx=8)
doc_table_box=tk.Frame(doctors_tab,bg=BG); doc_table_box.pack(fill="both",expand=True,padx=20,pady=10)
doctors_tree=ttk.Treeview(doc_table_box,columns=("ID","Name","Specialty","Phone"),show="headings")
for col in ("ID","Name","Specialty","Phone"):
    doctors_tree.heading(col,text=col); doctors_tree.column(col,width=180,anchor="center")
doctors_tree.pack(fill="both",expand=True)
tk.Button(doctors_tab,text="REMOVE SELECTED DOCTOR",command=delete_doctor,bg=RED,fg=WHITE,relief="flat",padx=12,pady=8).pack(anchor="w",padx=20,pady=(0,15))

# Bed management

tk.Label(beds_tab,text=f"Bed Availability — {TOTAL_BEDS} Total Beds",bg=BG,fg=NAVY,font=("Arial",18,"bold")).pack(anchor="w",padx=20,pady=15)
tk.Label(beds_tab,text="Green = Available    Red = Occupied. Beds are assigned automatically during registration and released on discharge.",bg=BG,fg=TEXT,font=("Arial",10)).pack(anchor="w",padx=20,pady=(0,12))
beds_grid=tk.Frame(beds_tab,bg=BG); beds_grid.pack(fill="both",expand=True,padx=20,pady=10)

# Start app
create_database()
refresh_all()
root.mainloop()
