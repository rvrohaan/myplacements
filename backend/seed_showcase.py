"""Seed one dense, realistic tenant for the product walkthrough video.

``seed_demo.py`` creates empty colleges so you can see two branded portals side
by side. This creates the opposite: a single college with enough history behind
it that every screen in the app has something true to show - a placement season
part-way through, with completed drives, live offers, overdue follow-ups, an
officer lead waiting on a review and a fortnight of daily updates.

    cd backend && .\\venv\\Scripts\\Activate.ps1 && python seed_showcase.py

    http://demo.localhost:5173   head@demo.edu / demo1234   (placement head)
                                 priya@demo.edu / demo1234  (placement officer)
                                 CS26014 / demo1234         (student portal)

The dataset is deterministic (fixed seed, dates derived from today) so the
recording can be re-run and look the same. Re-running REPLACES everything owned
by the college whose code is "demo" and touches nothing else - pass --keep to
refuse instead of replacing.
"""

from __future__ import annotations

import hashlib
import random
import sys
from datetime import date, datetime, timedelta

from sqlalchemy import text

import app.models  # noqa: F401  - register every model before create_all
from app.core.database import Base, SessionLocal, engine
from app.core.migrations import run_migrations
from app.core.security import get_password_hash
from app.models.college import College
from app.models.communication import Communication, CommunicationType
from app.models.company import Company, CompanyRole, CompanyStatus, HRContact
from app.models.daily_update import DailyUpdate
from app.models.drive import (
    Drive,
    DriveMode,
    DriveParticipant,
    DriveRound,
    DriveRoundResult,
    DriveStatus,
    ParticipantStatus,
)
from app.models.job_lead import JobLead, JobLeadScan, JobPosting
from app.models.notification import Notification
from app.models.offer import Offer, OfferStatus
from app.models.officer import CompanyAssignment, PlacementOfficer
from app.models.student import PlacementStatus, Student
from app.models.training import StudentTraining, TrainingModule
from app.models.user import User, UserRole
from app.services import skills as skills_service
from app.services.job_scan import posting_key
from app.services.placement import sync_student_placement
from app.services.student_scoring import assess

CODE = "demo"
COLLEGE_NAME = "Meridian Institute of Technology"
CITY = "Bengaluru"
PASSWORD = "demo1234"
BATCH = 2026

rng = random.Random(20260913)
TODAY = date.today()
NOW = datetime.utcnow()


def days_ago(n: int) -> datetime:
    return NOW - timedelta(days=n)


def days_ahead(n: int) -> datetime:
    return NOW + timedelta(days=n)


def say(line: str) -> None:
    print(line, flush=True)


# --- staff ------------------------------------------------------------------
# (email local part, name, role, department)
STAFF = [
    ("principal", "Dr. K. Venkatesh", UserRole.PRINCIPAL, None),
    ("head", "Dr. Anjali Rao", UserRole.PRO_CHANCELLOR, "Placements"),
    ("deputy", "Suresh Menon", UserRole.DEPUTY_PRO_CHANCELLOR, "Placements"),
    ("priya", "Priya Nair", UserRole.PLACEMENT_OFFICER, "Placements"),
    ("arjun", "Arjun Desai", UserRole.PLACEMENT_OFFICER, "Placements"),
    ("farah", "Farah Khan", UserRole.PLACEMENT_OFFICER, "Placements"),
    ("ramesh", "Ramesh Gupta", UserRole.DEPARTMENT_COORDINATOR, "CSE"),
]

# officer key -> (region, sector expertise, target companies, target offers)
OFFICER_PROFILES = {
    "priya": ("South India", "IT Services, Consulting", 12, 140),
    "arjun": ("West India", "Core Engineering, Automotive, Manufacturing", 10, 70),
    "farah": ("North India", "Product, Fintech, Semiconductor", 8, 55),
}

# --- companies --------------------------------------------------------------
# name, sector, location, size, status, mou, hiring pattern, branches, min cgpa,
# salary min, salary max, previous visits, owning officer, source, review status
COMPANIES = [
    ("Infosys", "IT Services", "Bengaluru", "Large (200k+)", CompanyStatus.PRIORITY,
     "signed", "Annual, Sep-Nov", "CSE, ISE, ECE, EEE", 6.5, 3.6, 9.5, 7, "priya", None, None),
    ("Tata Consultancy Services", "IT Services", "Chennai", "Large (600k+)", CompanyStatus.PRIORITY,
     "signed", "Annual, Aug-Oct", "CSE, ISE, ECE, EEE, ME", 6.0, 3.4, 11.5, 9, "priya", None, None),
    ("Wipro", "IT Services", "Bengaluru", "Large (200k+)", CompanyStatus.DORMANT,
     "expired", "Was annual; no visit since 2024", "CSE, ISE, ECE", 6.0, 3.5, 6.5, 4, "priya", None, None),
    ("Cognizant", "IT Services", "Chennai", "Large (350k+)", CompanyStatus.ACTIVE,
     "signed", "Annual, Sep", "CSE, ISE, ECE", 6.0, 4.0, 6.75, 5, "priya", None, None),
    ("HCLTech", "IT Services", "Noida", "Large (220k+)", CompanyStatus.DORMANT,
     "none", "Last visited 2023", "CSE, ISE, ECE", 6.0, 3.5, 4.5, 2, "priya", None, None),
    ("Accenture", "Consulting", "Bengaluru", "Large (700k+)", CompanyStatus.ACTIVE,
     "signed", "Annual, Oct-Dec", "All branches", 6.5, 4.6, 6.5, 6, "priya", None, None),
    ("Deloitte USI", "Consulting", "Hyderabad", "Large (100k+)", CompanyStatus.ACTIVE,
     "in_progress", "Annual, Nov", "CSE, ISE, ECE", 7.0, 7.0, 9.0, 3, "priya", None, None),
    ("Zoho", "Product", "Chennai", "Mid (15k)", CompanyStatus.ACTIVE,
     "signed", "Annual, Aug", "CSE, ISE", 7.0, 6.5, 10.0, 4, "farah", None, None),
    ("Freshworks", "SaaS", "Chennai", "Mid (5k)", CompanyStatus.ACTIVE,
     "in_progress", "Selective, 1-2 roles", "CSE, ISE", 7.5, 9.0, 14.0, 2, "farah", None, None),
    ("Razorpay", "Fintech", "Bengaluru", "Mid (3k)", CompanyStatus.PRIORITY,
     "signed", "Annual, Sep", "CSE, ISE, ECE", 7.5, 12.0, 18.0, 2, "farah", None, None),
    ("PhonePe", "Fintech", "Bengaluru", "Mid (5k)", CompanyStatus.ACTIVE,
     "in_progress", "Annual, Nov-Dec", "CSE, ISE", 8.0, 14.0, 22.0, 1, "farah", None, None),
    ("Swiggy", "Consumer Tech", "Bengaluru", "Mid (6k)", CompanyStatus.ACTIVE,
     "none", "Interns first, PPO route", "CSE, ISE", 7.5, 10.0, 16.0, 1, "farah", None, None),
    ("Qualcomm", "Semiconductor", "Bengaluru", "Large (50k)", CompanyStatus.PRIORITY,
     "signed", "Annual, Dec", "ECE, EEE, CSE", 8.0, 16.0, 24.0, 2, "farah", None, None),
    ("Texas Instruments", "Semiconductor", "Bengaluru", "Large (30k)", CompanyStatus.NEW,
     "none", "First contact made", "ECE, EEE", 8.5, 18.0, 26.0, 0, "farah", None, None),
    ("Bosch", "Automotive", "Bengaluru", "Large (400k)", CompanyStatus.ACTIVE,
     "signed", "Annual, Oct", "ME, EEE, ECE", 7.0, 6.5, 9.0, 5, "arjun", None, None),
    ("L&T Technology Services", "Engineering Services", "Mysuru", "Large (23k)", CompanyStatus.ACTIVE,
     "signed", "Annual, Sep-Oct", "ME, EEE, ECE, CIV", 6.5, 4.5, 6.5, 4, "arjun", None, None),
    ("Mahindra & Mahindra", "Automotive", "Chennai", "Large (250k)", CompanyStatus.NEW,
     "none", "Awaiting first campus slot", "ME, EEE", 7.0, 7.0, 9.5, 0, "arjun", None, None),
    ("Ather Energy", "Electric Vehicles", "Bengaluru", "Mid (2k)", CompanyStatus.NEW,
     "none", "Lead from an alumnus", "ME, EEE, ECE", 7.5, 8.0, 12.0, 0, "arjun", "officer_lead", "approved"),
    ("Zetwerk", "Manufacturing Tech", "Bengaluru", "Mid (2.5k)", CompanyStatus.NEW,
     "none", "Unverified - lead pending review", "ME, CIV, EEE", 7.0, 6.0, 9.0, 0, "arjun", "officer_lead", "pending"),
    ("Juspay", "Fintech", "Bengaluru", "Mid (1.5k)", CompanyStatus.NEW,
     "none", "Unverified - lead pending review", "CSE, ISE", 8.0, 15.0, 20.0, 0, "farah", "officer_lead", "pending"),
]

# company -> [(name, designation, email, mobile, region, strength,
#              last contacted N days ago, next follow-up in N days, next action)]
# A negative follow-up offset is deliberately overdue.
HR_CONTACTS = {
    "Infosys": [
        ("Meera Krishnan", "Senior Manager - Campus Hiring", "meera.k@infosys.example", "+91 98450 11234",
         "South India", 5, 6, 4, "Share the signed MoU renewal and the 2026 batch profile"),
        ("Vivek Ranganathan", "Talent Acquisition Lead", "vivek.r@infosys.example", "+91 98450 11987",
         "South India", 4, 21, 9, "Confirm the pre-placement talk slot"),
    ],
    "Tata Consultancy Services": [
        ("Shalini Bose", "Campus Recruitment Head - South", "shalini.b@tcs.example", "+91 99000 22145",
         "South India", 5, 3, 11, "Send the NQT eligible-student list"),
    ],
    "Wipro": [
        ("Nandita Pillai", "Manager - Early Careers", "nandita.p@wipro.example", "+91 98860 44321",
         "South India", 2, 118, -9, "Re-open the conversation - dormant since 2024"),
    ],
    "Cognizant": [
        ("Rahul Srivastava", "Campus Lead", "rahul.s@cognizant.example", "+91 90080 55210",
         "South India", 4, 14, 6, "Lock the assessment date"),
    ],
    "HCLTech": [
        ("Ankit Bhardwaj", "TA Partner", "ankit.b@hcltech.example", "+91 98110 77654",
         "North India", 2, 96, -3, "Cold outreach - no reply to the last two mails"),
    ],
    "Accenture": [
        ("Divya Sundaram", "Campus Program Manager", "divya.s@accenture.example", "+91 99450 33321",
         "South India", 4, 9, 5, "Get the JD for the Advanced App Engineering role"),
    ],
    "Deloitte USI": [
        ("Karthik Reddy", "Recruiting Manager", "karthik.r@deloitte.example", "+91 96760 88112",
         "South India", 3, 17, 2, "Follow up on the MoU draft sitting with their legal team"),
    ],
    "Zoho": [
        ("Lakshmi Narayanan", "Head - University Relations", "lakshmi.n@zoho.example", "+91 94440 66123",
         "South India", 5, 11, 13, "Plan the Zoho Schools workshop for pre-final years"),
    ],
    "Freshworks": [
        ("Sneha Iyer", "Campus Recruiter", "sneha.i@freshworks.example", "+91 98407 99231",
         "South India", 3, 25, 1, "Chase the shortlist feedback from round 2"),
    ],
    "Razorpay": [
        ("Aditya Kulkarni", "Engineering Hiring Manager", "aditya.k@razorpay.example", "+91 98800 12345",
         "South India", 4, 2, 3, "Share the final-round schedule for the 14 shortlisted"),
        ("Ritu Agarwal", "Talent Partner", "ritu.a@razorpay.example", "+91 98800 54321",
         "South India", 4, 8, 8, "Confirm the offer-release date"),
    ],
    "PhonePe": [
        ("Nikhil Chandra", "Campus Hiring Lead", "nikhil.c@phonepe.example", "+91 99720 45678",
         "South India", 3, 19, 7, "Pin down the December drive date"),
    ],
    "Swiggy": [
        ("Pooja Shetty", "University Relations", "pooja.s@swiggy.example", "+91 90190 32145",
         "South India", 3, 12, 10, "Convert last year's four interns to PPO conversations"),
    ],
    "Qualcomm": [
        ("Srinivas Achar", "Staff Engineer - Hiring Committee", "srinivas.a@qualcomm.example", "+91 98450 87654",
         "South India", 4, 5, 6, "Send the ECE VLSI-elective student list"),
    ],
    "Texas Instruments": [
        ("Harini Varma", "Campus Relations", "harini.v@ti.example", "+91 97400 11223",
         "South India", 2, 32, -2, "First follow-up after the introductory mail"),
    ],
    "Bosch": [
        ("Ganesh Prabhu", "Manager - Campus & Diversity Hiring", "ganesh.p@bosch.example", "+91 98860 90012",
         "South India", 5, 7, 12, "Book the October GET drive slot"),
        ("Anita Fernandes", "HR Business Partner", "anita.f@bosch.example", "+91 98860 90034",
         "South India", 3, 30, 15, "Introduce the new MoU point of contact"),
    ],
    "L&T Technology Services": [
        ("Mohan Rao", "Head - Campus Engagement", "mohan.r@ltts.example", "+91 96320 77889",
         "South India", 4, 16, 4, "Share the mechanical-branch shortlist criteria"),
    ],
    "Mahindra & Mahindra": [
        ("Deepak Joshi", "Campus Lead - Auto Sector", "deepak.j@mahindra.example", "+91 98200 66554",
         "West India", 2, 27, -5, "Second attempt at a campus slot for Jan 2027"),
    ],
    "Ather Energy": [
        ("Kavya Ramesh", "Talent Acquisition", "kavya.r@ather.example", "+91 97310 22110",
         "South India", 3, 10, 5, "Send the battery-systems elective syllabus"),
    ],
    "Zetwerk": [
        ("Imran Sheikh", "Recruiter", "imran.s@zetwerk.example", "+91 91080 44556",
         "South India", 2, 4, 6, "Awaiting the head's approval before formal outreach"),
    ],
    "Juspay": [
        ("Tanvi Menon", "People Team", "tanvi.m@juspay.example", "+91 99020 33445",
         "South India", 3, 6, 8, "Awaiting the head's approval before formal outreach"),
    ],
}

# company -> [(title, role_type, status, ctc_min, ctc_max, stipend, openings,
#              location, work mode, branches, min cgpa, skills)]
COMPANY_ROLES = {
    "Infosys": [
        ("Systems Engineer", "full_time", "open", 3.6, 3.6, None, 120, "Mysuru", "onsite",
         "CSE, ISE, ECE, EEE", 6.5, "Java, SQL, OOP"),
        ("Digital Specialist Engineer", "full_time", "open", 9.5, 9.5, None, 15, "Bengaluru", "hybrid",
         "CSE, ISE", 7.5, "DSA, System Design, Java"),
    ],
    "Tata Consultancy Services": [
        ("Ninja (NQT)", "full_time", "open", 3.4, 3.4, None, 150, "Multiple", "onsite",
         "All branches", 6.0, "Aptitude, Programming Fundamentals"),
        ("Prime (NQT)", "full_time", "open", 9.0, 11.5, None, 20, "Multiple", "hybrid",
         "CSE, ISE, ECE", 7.5, "DSA, DBMS, OS"),
    ],
    "Zoho": [
        ("Member Technical Staff", "full_time", "open", 6.5, 10.0, None, 18, "Chennai", "onsite",
         "CSE, ISE", 7.0, "C, Data Structures, Problem Solving"),
    ],
    "Razorpay": [
        ("Software Development Engineer I", "full_time", "open", 12.0, 18.0, None, 8, "Bengaluru", "hybrid",
         "CSE, ISE, ECE", 7.5, "DSA, Backend, System Design"),
    ],
    "Swiggy": [
        ("Software Engineering Intern", "internship_ppo", "open", None, None, 60000.0, 6, "Bengaluru", "onsite",
         "CSE, ISE", 7.5, "DSA, Python, APIs"),
    ],
    "Qualcomm": [
        ("Engineer - Digital Design", "full_time", "open", 16.0, 24.0, None, 5, "Bengaluru", "onsite",
         "ECE, EEE", 8.0, "Verilog, VLSI, Computer Architecture"),
    ],
    "Bosch": [
        ("Graduate Engineer Trainee", "full_time", "open", 6.5, 9.0, None, 25, "Bengaluru", "onsite",
         "ME, EEE, ECE", 7.0, "Embedded C, CAD, Manufacturing"),
    ],
    "L&T Technology Services": [
        ("Graduate Engineer Trainee", "full_time", "open", 4.5, 6.5, None, 40, "Mysuru", "onsite",
         "ME, EEE, ECE, CIV", 6.5, "CAD, CAE, Design"),
    ],
    "Deloitte USI": [
        ("Analyst - Technology", "full_time", "open", 7.0, 9.0, None, 12, "Hyderabad", "hybrid",
         "CSE, ISE, ECE", 7.0, "SQL, Analytics, Communication"),
    ],
    "Accenture": [
        ("Associate Software Engineer", "full_time", "open", 4.6, 4.6, None, 90, "Bengaluru", "hybrid",
         "All branches", 6.5, "Programming Fundamentals, Communication"),
    ],
    "Freshworks": [
        ("Associate Product Engineer", "full_time", "open", 9.0, 14.0, None, 6, "Chennai", "hybrid",
         "CSE, ISE", 7.5, "DSA, Ruby, React"),
    ],
    "PhonePe": [
        ("Software Engineer I", "full_time", "open", 14.0, 22.0, None, 4, "Bengaluru", "onsite",
         "CSE, ISE", 8.0, "DSA, Java, Distributed Systems"),
    ],
    "Cognizant": [
        ("Programmer Analyst Trainee", "full_time", "open", 4.0, 4.0, None, 80, "Chennai", "hybrid",
         "CSE, ISE, ECE", 6.0, "Programming Fundamentals, SQL"),
    ],
    "Ather Energy": [
        ("Battery Systems Engineer", "full_time", "on_hold", 8.0, 12.0, None, 3, "Bengaluru", "onsite",
         "EEE, ECE, ME", 7.5, "Embedded C, Power Electronics"),
    ],
}

# --- students ---------------------------------------------------------------
FIRST_NAMES = [
    "Aarav", "Aditi", "Advait", "Ananya", "Arnav", "Bhavya", "Chirag", "Darshan",
    "Deepika", "Dhruv", "Gayatri", "Harsha", "Ishaan", "Janhavi", "Kabir", "Kavya",
    "Keerthi", "Lakshmi", "Manish", "Meghana", "Naveen", "Neha", "Nikhil", "Pallavi",
    "Pranav", "Priyanka", "Rahul", "Rakshita", "Rithvik", "Riya", "Rohit", "Sahana",
    "Sanjana", "Shreyas", "Siddharth", "Sneha", "Sourav", "Swathi", "Tanvi", "Tejas",
    "Ujwal", "Vaishnavi", "Varun", "Vidya", "Vikram", "Yashas", "Zoya", "Anirudh",
    "Charita", "Farhan", "Gagan", "Hema", "Ibrahim", "Jyothi", "Karan", "Latha",
    "Mohit", "Nandini", "Omkar", "Pavan",
]
LAST_NAMES = [
    "Acharya", "Bhat", "Chandrashekar", "Desai", "Gowda", "Hegde", "Iyengar", "Jain",
    "Kamath", "Kulkarni", "Menon", "Nair", "Patil", "Rao", "Reddy", "Shetty",
    "Sharma", "Prasad", "Verma", "Bhandari",
]

BRANCHES = [
    # (branch code, roll prefix, how many students, typical skills pool)
    ("CSE", "CS", 22, ["Python", "Java", "React", "SQL", "DSA", "Node.js", "Git", "AWS", "MongoDB", "Machine Learning"]),
    ("ISE", "IS", 14, ["Java", "Spring Boot", "SQL", "DSA", "JavaScript", "Docker", "REST APIs", "Python"]),
    ("ECE", "EC", 14, ["C", "Verilog", "Embedded C", "MATLAB", "VLSI", "Python", "Signal Processing"]),
    ("ME", "ME", 10, ["AutoCAD", "SolidWorks", "ANSYS", "Thermodynamics", "GD&T", "CATIA", "Manufacturing"]),
]

TRAINING_MODULES = [
    ("Aptitude Bootcamp", "aptitude", "Quantitative, logical and verbal reasoning for placement tests.",
     "Aptitude, Logical Reasoning"),
    ("DSA Intensive", "technical", "Eight weeks of data structures, algorithms and contest practice.",
     "DSA, Problem Solving, Python"),
    ("Communication & Group Discussion", "soft_skills", "Spoken English, GD technique and presentation skills.",
     "Communication, Group Discussion"),
    ("Resume & LinkedIn Lab", "soft_skills", "Building a one-page resume and a searchable LinkedIn profile.",
     "Resume Writing, Personal Branding"),
    ("Mock Interview Series", "interview", "Three rounds of technical and HR mock interviews with feedback.",
     "Interview Skills, Communication"),
    ("Core Engineering Refresher", "technical", "Branch-core revision for mechanical and electronics recruiters.",
     "Thermodynamics, Embedded C, Manufacturing"),
]

# --- job postings for the Opportunity Radar ---------------------------------
POSTINGS = [
    ("Siemens Healthineers", "Graduate Trainee Engineer", "job", "Bengaluru", "onsite",
     "B.E./B.Tech 2026, ECE/EEE/ME, 7.0+", "6.5 - 8.5 LPA", 1, "Siemens Careers", "high",
     "Rolling graduate-trainee intake across imaging and diagnostics; applications open until the end of the month."),
    ("Nutanix", "Member of Technical Staff - Intern", "internship", "Bengaluru", "hybrid",
     "Pre-final year, CSE/ISE, 8.0+", "Stipend 80,000/month", 2, "Nutanix Careers", "high",
     "Six-month internship with a strong PPO record; the posting names campus hiring explicitly."),
    ("Continental Automotive", "Software Engineer - ADAS", "job", "Bengaluru", "onsite",
     "B.E./B.Tech 2026, ECE/CSE, 7.5+", "8 - 11 LPA", 2, "LinkedIn", "medium",
     "Fresher-tagged ADAS role; the team has hired from Bengaluru colleges before."),
    ("Sonata Software", "Associate Engineer", "job", "Bengaluru", "hybrid",
     "B.E./B.Tech 2026, any branch, 6.5+", "4.5 LPA", 3, "Naukri Campus", "medium",
     "Bulk fresher hiring for application support and development."),
    ("Rivigo Labs", "Backend Engineer Intern", "internship", "Remote", "remote",
     "Pre-final/final year, CSE/ISE", "Stipend 40,000/month", 4, "Internshala", "low",
     "Remote internship; the company page has not been verified against an official careers site."),
    ("Tejas Networks", "Graduate Engineer Trainee", "job", "Bengaluru", "onsite",
     "B.E./B.Tech 2026, ECE/EEE, 7.0+", "7 - 9 LPA", 5, "Tejas Careers", "high",
     "Annual GET intake for telecom hardware and embedded teams."),
    ("Zluri", "Product Engineer", "job", "Bengaluru", "hybrid",
     "B.E./B.Tech 2026, CSE/ISE, 7.5+", "10 - 14 LPA", 6, "AngelList", "medium",
     "Series-B SaaS hiring its first fresher cohort."),
    ("Godrej & Boyce", "Graduate Engineer Trainee - Manufacturing", "job", "Mumbai", "onsite",
     "B.E./B.Tech 2026, ME/Production, 7.0+", "6 - 7.5 LPA", 8, "Godrej Careers", "high",
     "Manufacturing GET programme with a Bengaluru plant rotation."),
    ("Postman", "Associate Software Engineer", "job", "Bengaluru", "hybrid",
     "B.E./B.Tech 2026, CSE/ISE, 8.0+", "16 - 20 LPA", 9, "Postman Careers", "high",
     "Small fresher cohort; the posting asks for a public GitHub portfolio."),
    ("Hitachi Energy", "Design Engineer Trainee", "job", "Chennai", "onsite",
     "B.E./B.Tech 2026, EEE/ECE, 7.0+", "6.5 - 8 LPA", 11, "Hitachi Careers", "medium",
     "Power-systems design trainee role open to 2026 graduates."),
]


def wipe(db, college: College) -> None:
    """Delete everything owned by this one college. Scoped by college_id only."""
    cid = college.id
    student_ids = [s.id for s in db.query(Student).filter(Student.college_id == cid)]
    drive_ids = [d.id for d in db.query(Drive).filter(Drive.college_id == cid)]
    company_ids = [c.id for c in db.query(Company).filter(Company.college_id == cid)]
    officer_ids = [o.id for o in db.query(PlacementOfficer).filter(PlacementOfficer.college_id == cid)]
    participant_ids = [
        p.id for p in db.query(DriveParticipant).filter(DriveParticipant.drive_id.in_(drive_ids or [-1]))
    ]
    round_ids = [r.id for r in db.query(DriveRound).filter(DriveRound.drive_id.in_(drive_ids or [-1]))]
    module_ids = [m.id for m in db.query(TrainingModule).filter(TrainingModule.college_id == cid)]

    def bulk(model, column, ids):
        if ids:
            db.query(model).filter(column.in_(ids)).delete(synchronize_session=False)

    # The student's coach records first: they point at drive applications,
    # companies and staff users, all of which go below. Children before parents.
    for table in ("reassessments", "readiness_snapshots", "exam_sessions", "achievements",
                  "practice_attempts", "prep_plans"):
        db.execute(text(f"DELETE FROM {table} WHERE student_id = ANY(:ids)"), {"ids": student_ids or [-1]})
    db.execute(text("DELETE FROM competency_roles WHERE college_id = :cid"), {"cid": cid})

    bulk(DriveRoundResult, DriveRoundResult.round_id, round_ids)
    bulk(DriveRound, DriveRound.drive_id, drive_ids)
    bulk(DriveParticipant, DriveParticipant.drive_id, drive_ids)
    db.query(Offer).filter(Offer.student_id.in_(student_ids or [-1])).delete(synchronize_session=False)
    bulk(StudentTraining, StudentTraining.module_id, module_ids)
    db.query(TrainingModule).filter(TrainingModule.college_id == cid).delete(synchronize_session=False)
    db.query(DailyUpdate).filter(DailyUpdate.college_id == cid).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.college_id == cid).delete(synchronize_session=False)
    db.query(JobLead).filter(JobLead.college_id == cid).delete(synchronize_session=False)
    # Postings and scans are platform-wide, so only the ones this script minted
    # go: the exact company/role pairs in POSTINGS, and scans triggered by a user
    # of this college. Anything a real scan found is left alone.
    #
    # Matched on the columns rather than on dedupe_key, because a startup
    # migration rewrites every key to its normalised company|role form - a key
    # this script wrote would not survive to be recognised on the next run.
    minted = {(name, role) for (name, role, *_rest) in POSTINGS}
    demo_postings = [
        p.id
        for p in db.query(JobPosting.id, JobPosting.company_name, JobPosting.role_title)
        if (p.company_name, p.role_title) in minted
    ]
    user_ids = [u.id for u in db.query(User).filter(User.college_id == cid)]
    demo_scans = [
        s.id for s in db.query(JobLeadScan).filter(JobLeadScan.triggered_by_id.in_(user_ids or [-1]))
    ]
    bulk(JobLead, JobLead.posting_id, demo_postings)
    bulk(JobPosting, JobPosting.id, demo_postings)
    if demo_scans:
        db.query(JobPosting).filter(JobPosting.scan_id.in_(demo_scans)).update(
            {"scan_id": None}, synchronize_session=False
        )
        db.query(JobLeadScan).filter(JobLeadScan.id.in_(demo_scans)).delete(synchronize_session=False)
    db.query(Communication).filter(Communication.college_id == cid).delete(synchronize_session=False)
    bulk(HRContact, HRContact.company_id, company_ids)
    bulk(CompanyRole, CompanyRole.company_id, company_ids)
    bulk(CompanyAssignment, CompanyAssignment.company_id, company_ids)
    db.query(Drive).filter(Drive.college_id == cid).delete(synchronize_session=False)
    db.query(Company).filter(Company.college_id == cid).delete(synchronize_session=False)
    db.execute(
        text("DELETE FROM student_skills WHERE student_id = ANY(:ids)"),
        {"ids": student_ids or [-1]},
    )
    db.query(Student).filter(Student.college_id == cid).delete(synchronize_session=False)
    db.query(PlacementOfficer).filter(PlacementOfficer.college_id == cid).delete(synchronize_session=False)
    db.query(User).filter(User.college_id == cid).delete(synchronize_session=False)
    db.flush()
    say(f"  wiped previous data for college '{college.code}'")


def make_user(db, email: str, name: str, role: UserRole, college_id: int, department=None) -> User:
    user = User(
        email=email,
        full_name=name,
        hashed_password=get_password_hash(PASSWORD),
        role=role,
        department=department,
        college_id=college_id,
        is_active=True,
        must_reset_password=False,
    )
    db.add(user)
    db.flush()
    return user


def seed_students(db, college: College) -> list[Student]:
    students: list[Student] = []
    for branch, prefix, count, pool in BRANCHES:
        for i in range(1, count + 1):
            roll = f"{prefix}{BATCH % 100}{i:03d}"
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            cgpa = round(rng.triangular(5.4, 9.6, 7.6), 2)
            backlogs = 0 if cgpa > 6.6 else rng.choice([0, 0, 1, 1, 2])
            chosen = rng.sample(pool, rng.randint(3, min(6, len(pool))))
            user = make_user(
                db,
                f"{roll.lower()}@{CODE}.student.myplacements.in",
                name,
                UserRole.STUDENT,
                college.id,
                branch,
            )
            student = Student(
                user_id=user.id,
                roll_number=roll,
                branch=branch,
                batch_year=BATCH,
                cgpa=cgpa,
                backlogs=backlogs,
                certifications=rng.choice(
                    [None, "NPTEL - Programming in Java", "AWS Cloud Practitioner",
                     "Coursera - Machine Learning", "NPTEL - Design of Machine Elements", None]
                ),
                internships=rng.choice(
                    [None, None, "6-week summer intern, local startup",
                     "2-month intern, Bosch (unpaid)", "Research intern, department lab"]
                ),
                projects=rng.choice(
                    ["Final-year project: campus placement portal",
                     "Mini project: IoT-based energy monitor",
                     "Capstone: EV battery thermal model",
                     "Mini project: sentiment analysis on product reviews"]
                ),
                linkedin_url=f"https://linkedin.com/in/{name.split()[0].lower()}-{roll.lower()}",
                placement_preference=rng.choice(["Software", "Core", "Analytics", "Any"]),
                location_preference=rng.choice(["Bengaluru", "Bengaluru, Chennai", "Any", "Hyderabad"]),
                placement_status=PlacementStatus.UNPLACED,
                college_id=college.id,
            )
            db.add(student)
            db.flush()
            skills_service.record(db, student, chosen, source=skills_service.OFFICER,
                                  evidence="Entered by the placement office at profile import")
            student.readiness_score, student.risk_category = assess(
                cgpa, backlogs, student.skills, PlacementStatus.UNPLACED
            )
            students.append(student)

    # A few students are out of the placement pool for honest reasons.
    for s in rng.sample(students, 4):
        s.placement_status = PlacementStatus.HIGHER_STUDIES
        s.higher_studies_plan = True
    for s in rng.sample([s for s in students if s.placement_status == PlacementStatus.UNPLACED], 2):
        s.placement_status = PlacementStatus.OPTED_OUT

    db.flush()
    say(f"  + {len(students)} students across {len(BRANCHES)} branches")
    return students


def seed_companies(db, college: College, officers: dict, staff: dict) -> dict:
    companies: dict[str, Company] = {}
    for (name, sector, location, size, status, mou, pattern, branches, min_cgpa,
         sal_min, sal_max, visits, owner, source, review) in COMPANIES:
        creator = staff[owner] if source == "officer_lead" else staff["head"]
        slug = name.split()[0].lower().replace("&", "and")
        company = Company(
            name=name,
            sector=sector,
            domain=f"{slug}.example",
            location=location,
            size=size,
            website=f"https://www.{slug}.example",
            products_services=f"{sector} - see the company profile for the full description.",
            status=status,
            mou_status=mou,
            hiring_pattern=pattern,
            preferred_branches=branches,
            min_cgpa=min_cgpa,
            salary_min=sal_min,
            salary_max=sal_max,
            previous_visit_count=visits,
            notes=None,
            college_id=college.id,
            source=source,
            review_status=review,
            created_by_id=creator.id,
            created_at=days_ago(rng.randint(40, 400)),
        )
        db.add(company)
        db.flush()
        companies[name] = company

        for (cname, desig, email, mobile, region, strength, last_days, next_days,
             action) in HR_CONTACTS.get(name, []):
            handle = f"{cname.split()[0].lower()}-{cname.split()[-1].lower()}"
            db.add(HRContact(
                company_id=company.id,
                name=cname,
                designation=desig,
                email=email,
                mobile=mobile,
                linkedin=f"https://linkedin.com/in/{handle}",
                region=region,
                response_status=(
                    "responsive" if strength >= 4 else ("slow" if strength == 3 else "unresponsive")
                ),
                relationship_strength=strength,
                last_contacted_at=days_ago(last_days),
                next_followup_date=days_ahead(next_days),
                next_action=action,
            ))

        for (title, rtype, rstatus, cmin, cmax, stipend, openings, rloc, mode,
             rbranches, rcgpa, rskills) in COMPANY_ROLES.get(name, []):
            db.add(CompanyRole(
                company_id=company.id,
                title=title,
                role_type=rtype,
                status=rstatus,
                ctc_min=cmin,
                ctc_max=cmax,
                stipend=stipend,
                openings=openings,
                location=rloc,
                work_mode=mode,
                eligible_branches=rbranches,
                min_cgpa=rcgpa,
                max_backlogs=0,
                skills=rskills,
                job_description=(
                    f"{title} at {name}. {rskills} expected; campus offer for the {BATCH} batch."
                ),
                apply_deadline=days_ahead(rng.randint(10, 60)),
                college_id=college.id,
                created_by_id=staff[owner].id,
            ))

        # Every company is allocated to the officer who owns the relationship.
        db.add(CompanyAssignment(
            company_id=company.id,
            officer_id=officers[owner].id,
            assigned_at=days_ago(rng.randint(30, 200)),
            status="active",
            priority=(
                "high" if status == CompanyStatus.PRIORITY
                else ("low" if status == CompanyStatus.DORMANT else "normal")
            ),
            notes=None,
        ))

    db.flush()
    say(f"  + {len(companies)} companies, their HR contacts, roles and officer allocation")
    return companies


# company, role, day offset (negative = past), mode, status, ctc, branches,
# min cgpa, applicants, rounds [(name, appeared, passed)]. A None count is a
# round that has not been conducted yet.
DRIVES = [
    ("Tata Consultancy Services", "Ninja (NQT)", -74, DriveMode.ONLINE, DriveStatus.COMPLETED, 3.4,
     "CSE, ISE, ECE, EEE, ME", 6.0, 48,
     [("Online NQT", 46, 27), ("Technical Interview", 27, 16), ("HR Interview", 16, 14)]),
    ("Infosys", "Systems Engineer", -61, DriveMode.HYBRID, DriveStatus.COMPLETED, 3.6,
     "CSE, ISE, ECE, EEE", 6.5, 42,
     [("Aptitude + Coding", 40, 24), ("Technical Interview", 24, 15), ("HR Interview", 15, 13)]),
    ("Zoho", "Member Technical Staff", -52, DriveMode.OFFLINE, DriveStatus.COMPLETED, 8.0,
     "CSE, ISE", 7.0, 26,
     [("Programming Round 1", 26, 12), ("Programming Round 2", 12, 7), ("Technical + HR", 7, 5)]),
    ("Bosch", "Graduate Engineer Trainee", -38, DriveMode.OFFLINE, DriveStatus.COMPLETED, 7.2,
     "ME, EEE, ECE", 7.0, 22,
     [("Aptitude", 21, 13), ("Technical Interview", 13, 8), ("HR Interview", 8, 6)]),
    ("Deloitte USI", "Analyst - Technology", -25, DriveMode.ONLINE, DriveStatus.COMPLETED, 7.6,
     "CSE, ISE, ECE", 7.0, 30,
     [("Assessment", 28, 15), ("Case Interview", 15, 8), ("HR Interview", 8, 6)]),
    ("Accenture", "Associate Software Engineer", -14, DriveMode.ONLINE, DriveStatus.COMPLETED, 4.6,
     "All branches", 6.5, 51,
     [("Cognitive + Technical", 49, 30), ("Communication Assessment", 30, 22), ("HR Interview", 22, 19)]),
    ("Razorpay", "Software Development Engineer I", -2, DriveMode.HYBRID, DriveStatus.ONGOING, 14.0,
     "CSE, ISE, ECE", 7.5, 24,
     [("Online Assessment", 23, 14), ("Technical Round 1", 14, None),
      ("Technical Round 2", None, None), ("Hiring Manager", None, None)]),
    ("Qualcomm", "Engineer - Digital Design", 12, DriveMode.OFFLINE, DriveStatus.UPCOMING, 18.0,
     "ECE, EEE, CSE", 8.0, 11,
     [("Online Test", None, None), ("Technical Round 1", None, None), ("Technical Round 2", None, None)]),
    ("Freshworks", "Associate Product Engineer", 19, DriveMode.HYBRID, DriveStatus.UPCOMING, 11.0,
     "CSE, ISE", 7.5, 9,
     [("Online Assessment", None, None), ("Technical Interview", None, None), ("HR Interview", None, None)]),
    ("PhonePe", "Software Engineer I", 33, DriveMode.OFFLINE, DriveStatus.UPCOMING, 16.0,
     "CSE, ISE", 8.0, 7,
     [("Online Assessment", None, None), ("Technical Round 1", None, None), ("Technical Round 2", None, None)]),
    ("Swiggy", "Software Engineering Intern", 41, DriveMode.ONLINE, DriveStatus.UPCOMING, None,
     "CSE, ISE", 7.5, 6,
     [("Online Assessment", None, None), ("Technical Interview", None, None)]),
]


def seed_drives(db, college: College, companies: dict, students: list) -> list:
    available = [
        s for s in students
        if s.placement_status not in (PlacementStatus.HIGHER_STUDIES, PlacementStatus.OPTED_OUT)
    ]
    drives = []
    placed_ids: set[int] = set()

    for (cname, role, offset, mode, status, ctc, branches, min_cgpa, applicants, rounds) in DRIVES:
        company = companies[cname]
        when = days_ahead(offset) if offset >= 0 else days_ago(-offset)
        drive = Drive(
            company_id=company.id,
            job_role=role,
            drive_date=when,
            mode=mode,
            status=status,
            min_cgpa=min_cgpa,
            eligible_branches=branches,
            max_backlogs=0,
            ctc_offered=ctc,
            job_description=(
                f"{role} at {cname}, {BATCH} batch. Eligibility: {branches}, "
                f"{min_cgpa}+ CGPA, no active backlogs."
            ),
            location=company.location,
            registration_deadline=when - timedelta(days=7),
            total_rounds=len(rounds),
            notes=None,
            college_id=college.id,
            created_at=when - timedelta(days=21),
        )
        db.add(drive)
        db.flush()

        # Who applied: eligible students, biased to the eligible branches.
        wanted = None if branches == "All branches" else [b.strip() for b in branches.split(",")]
        pool = [
            s for s in available
            if (wanted is None or s.branch in wanted)
            and (s.cgpa or 0) >= min_cgpa
            and (s.backlogs or 0) == 0
        ]
        rng.shuffle(pool)
        picked = pool[:applicants]

        round_rows = []
        for n, (rname, appeared, passed) in enumerate(rounds, start=1):
            r = DriveRound(
                drive_id=drive.id,
                round_number=n,
                name=rname,
                appeared_count=appeared,
                passed_count=passed,
                conducted_at=(when + timedelta(days=n - 1)) if passed is not None else None,
            )
            db.add(r)
            round_rows.append(r)
        db.flush()

        # Walk the funnel: each conducted round keeps the first `passed` of
        # whoever was still standing, so the per-student results agree with the
        # counts on the round.
        conducted = [(r, spec) for r, spec in zip(round_rows, rounds) if spec[2] is not None]
        survivors = list(picked)
        per_round_survivors = []
        for r, (rname, appeared, passed) in conducted:
            went = survivors[: (appeared or len(survivors))]
            survivors = went[:passed]
            per_round_survivors.append((r, list(went), list(survivors)))

        last_round = conducted[-1][0] if conducted else None
        for s in picked:
            if status == DriveStatus.UPCOMING:
                p_status = ParticipantStatus.REGISTERED
            elif s in survivors:
                p_status = (
                    ParticipantStatus.SELECTED if status == DriveStatus.COMPLETED
                    else ParticipantStatus.IN_PROCESS
                )
            else:
                p_status = ParticipantStatus.REJECTED
            participant = DriveParticipant(
                drive_id=drive.id,
                student_id=s.id,
                status=p_status,
                rejection_reason=(
                    rng.choice([
                        "Did not clear the aptitude cut-off",
                        "Technical round - fundamentals",
                        "Did not appear",
                    ]) if p_status == ParticipantStatus.REJECTED else None
                ),
                registered_at=when - timedelta(days=rng.randint(8, 20)),
            )
            db.add(participant)
            db.flush()
            for r, went, cleared in per_round_survivors:
                if s not in went:
                    break
                db.add(DriveRoundResult(
                    round_id=r.id,
                    participant_id=participant.id,
                    appeared=True,
                    passed=s in cleared,
                    ctc=ctc if (r is last_round and s in cleared) else None,
                ))

        # A completed drive turns its selections into offers.
        if status == DriveStatus.COMPLETED:
            for s in survivors:
                if s.id in placed_ids and rng.random() < 0.6:
                    continue  # one student, one offer, most of the time
                offer_status = rng.choices(
                    [OfferStatus.ACCEPTED, OfferStatus.JOINED, OfferStatus.ISSUED, OfferStatus.REJECTED],
                    weights=[55, 20, 18, 7],
                )[0]
                db.add(Offer(
                    drive_id=drive.id,
                    company_id=company.id,
                    student_id=s.id,
                    ctc=ctc,
                    role=role,
                    location=company.location,
                    joining_date=days_ahead(rng.randint(150, 260)),
                    status=offer_status,
                    is_dream_offer=1 if (ctc or 0) >= 10 else 0,
                    created_at=when + timedelta(days=len(rounds) + 2),
                ))
                if offer_status in (OfferStatus.ACCEPTED, OfferStatus.JOINED):
                    placed_ids.add(s.id)

        drives.append(drive)

    db.flush()
    for s in students:
        sync_student_placement(db, s)
    db.flush()
    say(f"  + {len(drives)} drives with rounds, participants and the offers they produced")
    return drives


# Subject and note are kept together per channel: a WhatsApp line that reads
# "positive call, they want to increase the intake" is the kind of detail that
# makes a demo look assembled rather than lived in.
COMM_ENTRIES = {
    CommunicationType.EMAIL: [
        ("Sent the 2026 batch profile and branch strength",
         "Attached the branch-wise CGPA spread they asked for. Awaiting their headcount plan."),
        ("Shared the eligible-student list",
         "142 students clear the 6.5 cut-off with no active backlogs. Sent as a sheet."),
        ("Followed up on the MoU draft",
         "Still with their legal team. They expect it back within the fortnight."),
        ("Sent the drive date options for review",
         "Offered three slots in the first half of October; asked them to confirm one."),
        ("Shared the pre-placement talk agenda",
         "Ninety minutes, including a lab walkthrough. They want a student Q&A at the end."),
        ("Reminder - no response to the last mail",
         "Third mail on this thread. If nothing comes back this week it needs escalating."),
    ],
    CommunicationType.CALL: [
        ("Called to confirm the drive slot",
         "Slot confirmed verbally; written confirmation to follow from their side."),
        ("Discussed the shortlist criteria",
         "They will relax the CGPA bar to 6.5 if the coding scores hold up."),
        ("Chased the pending offer letters",
         "Letters are signed off internally and should reach students this week."),
        ("Checked in on this season's hiring numbers",
         "Positive call. They want to increase the intake over last year."),
    ],
    CommunicationType.MEETING: [
        ("Campus visit - walked HR through the labs",
         "Good visit. They were impressed by the embedded lab and asked about our VLSI electives."),
        ("Video call with the hiring manager",
         "Walked through last season's conversion. He wants sharper pre-screening this time."),
        ("Review meeting on last season's intake",
         "Twelve of fourteen joiners are still with them; that record is worth quoting."),
    ],
    CommunicationType.LINKEDIN: [
        ("Reconnected with the new TA lead",
         "The previous contact has moved on. Introduced the college and asked for a call."),
        ("Messaged after their fresher-hiring post",
         "They replied asking for the placement brochure - sent it the same evening."),
    ],
    CommunicationType.WHATSAPP: [
        ("Quick confirmation of the assessment link",
         "Link works; assessment window opens at 10am on the day."),
        ("Shared the attendance sheet",
         "Sent the signed attendance sheet from the drive for their records."),
    ],
}


def seed_communications(db, college: College, companies: dict, officers: dict, staff: dict) -> None:
    owner_of = {row[0]: row[12] for row in COMPANIES}
    first_contact = {}
    for c in db.query(HRContact).all():
        first_contact.setdefault(c.company_id, c)
    count = 0
    for name, company in companies.items():
        owner = owner_of[name]
        # A busier relationship has more history behind it.
        n = {
            CompanyStatus.PRIORITY: 6,
            CompanyStatus.ACTIVE: 4,
            CompanyStatus.NEW: 2,
            CompanyStatus.DORMANT: 1,
        }.get(company.status, 2)
        contact = first_contact.get(company.id)
        for i in range(n):
            ctype = rng.choice(list(CommunicationType))
            subject, note = rng.choice(COMM_ENTRIES[ctype])
            # The first entry for a busy company lands today, so the digest and
            # the dashboard's "activity today" have something real in them.
            when = days_ago(0) - timedelta(hours=rng.randint(1, 7)) if (i == 0 and n >= 4) \
                else days_ago(rng.randint(1, 110))
            db.add(Communication(
                college_id=college.id,
                company_id=company.id,
                logged_by_id=staff[owner].id,
                officer_id=officers[owner].id,
                officer_attribution="recorded",
                hr_contact_id=contact.id if contact else None,
                comm_type=ctype,
                subject=subject,
                notes=note,
                response_received=rng.choice(["yes", "yes", "no", "partial"]),
                next_followup_date=days_ahead(rng.randint(-6, 21)),
                communicated_at=when,
                created_at=when,
            ))
            count += 1
    db.flush()
    say(f"  + {count} logged communications, each attributed to the officer who made it")


def seed_training(db, college: College, students: list) -> None:
    modules = []
    for name, category, description, mskills in TRAINING_MODULES:
        m = TrainingModule(
            college_id=college.id,
            name=name,
            category=category,
            description=description,
            skills=mskills,
        )
        db.add(m)
        modules.append(m)
    db.flush()

    records = 0
    for s in students:
        for m in rng.sample(modules, rng.randint(2, 5)):
            status = rng.choices(["completed", "in_progress", "enrolled"], weights=[62, 23, 15])[0]
            db.add(StudentTraining(
                student_id=s.id,
                module_id=m.id,
                score=round(rng.triangular(45, 96, 74), 1) if status == "completed" else None,
                attendance_percent=round(rng.triangular(55, 100, 86), 1),
                mock_test_score=round(rng.triangular(40, 95, 70), 1) if status != "enrolled" else None,
                status=status,
                completed_at=days_ago(rng.randint(5, 90)) if status == "completed" else None,
            ))
            records += 1
    db.flush()
    for s in students:
        skills_service.sync_training_skills(db, s)
    db.flush()
    say(f"  + {len(modules)} training modules, {records} student records "
        f"(completions become verified skills)")


DAILY_HIGHLIGHTS = [
    "Closed the Infosys drive date; 42 students confirmed.",
    "Two HR calls with Bosch - the GET slot moved to the first week of October.",
    "Cleaned up the ECE eligibility list for Qualcomm.",
    "Visited Razorpay's office; met the hiring manager and the TA partner.",
    "Ran a mock interview session for 18 CSE students.",
    "Shared the batch profile with four dormant companies.",
]
DAILY_BLOCKERS = [
    "Wipro has not replied to three mails; may need the head to escalate.",
    "Waiting on the MoU draft from Deloitte's legal team.",
    None,
    None,
    "Transport for the offline Bosch drive is still unconfirmed.",
]
DAILY_PLANS = [
    "Follow up with TCS on the Prime shortlist.",
    "Call three dormant companies from the revival list.",
    "Prepare the branch-wise report for the review meeting.",
]


def seed_daily_updates(db, college: College, officers: dict, staff: dict) -> None:
    """Three weeks of filings, with the gaps and late entries a real week has."""
    filers = [("priya", "officer"), ("arjun", "officer"), ("farah", "officer"),
              ("ramesh", "coordinator")]
    filed = 0
    for back in range(0, 22):
        day = TODAY - timedelta(days=back)
        if day.weekday() == 6 and back > 0:
            continue  # Sundays off - except today, which the digest must show
        for key, kind in filers:
            # Today is deliberately part-filed: three in, one outstanding, which
            # is what the digest is for.
            if back == 0 and key == "arjun":
                continue
            if back > 0 and rng.random() < 0.12:
                continue
            late = rng.random() < 0.18
            escalate = rng.random() < 0.06
            midnight = datetime.combine(day, datetime.min.time())
            db.add(DailyUpdate(
                college_id=college.id,
                report_date=day,
                kind=kind,
                submitted_by_id=staff[key].id,
                officer_id=officers[key].id if kind == "officer" else None,
                work_mode=rng.choices(
                    ["office", "field", "travel", "wfh", "leave"],
                    weights=[55, 20, 8, 14, 3],
                )[0],
                highlights=rng.choice(DAILY_HIGHLIGHTS),
                blockers=rng.choice(DAILY_BLOCKERS),
                support_needed=rng.choice([
                    None, None,
                    "A signature on the MoU renewal.",
                    "Approval for the campus-visit travel claim.",
                ]),
                plan_tomorrow=rng.choice(DAILY_PLANS),
                needs_escalation=escalate,
                escalation_note=(
                    "Company has gone silent after committing to a date." if escalate else None
                ),
                manual_visits=rng.choice([0, 0, 1, 2]),
                manual_meetings=rng.choice([0, 1, 1, 2]),
                metrics={
                    "communications": rng.randint(0, 6),
                    "companies_touched": rng.randint(0, 4),
                    "drives_updated": rng.randint(0, 2),
                },
                submitted_at=midnight + timedelta(hours=20 if late else 17),
                status="late" if late else "on_time",
                created_at=midnight + timedelta(hours=18),
            ))
            filed += 1
    db.flush()
    say(f"  + {filed} daily updates over three weeks (with gaps, late filings and an escalation)")


def seed_radar(db, college: College, staff: dict) -> None:
    scan = JobLeadScan(
        scan_date=TODAY,
        started_at=NOW - timedelta(hours=6),
        finished_at=NOW - timedelta(hours=5, minutes=52),
        status="ok",
        found=len(POSTINGS),
        new_count=4,
        triggered_by_id=staff["head"].id,
        college_id=None,
    )
    db.add(scan)
    db.flush()

    postings = []
    for (cname, role, ltype, loc, mode, elig, comp, days, source, conf, summary) in POSTINGS:
        slug = cname.split()[0].lower()
        # A stable digest, not hash(): Python randomises string hashing per
        # process, so this would mint a different reference on every re-run.
        ref = int(hashlib.sha1((cname + role).encode()).hexdigest()[:12], 16)
        url = f"https://careers.{slug}.example/jobs/{ref % 100000}"
        p = JobPosting(
            company_name=cname,
            role_title=role,
            lead_type=ltype,
            location=loc,
            work_mode=mode,
            eligibility=elig,
            compensation=comp,
            posted_at=TODAY - timedelta(days=days),
            posted_label=f"{days} day{'s' if days != 1 else ''} ago",
            source_name=source,
            source_url=url,
            summary=summary,
            confidence=conf,
            verified=conf != "low",
            # The app's own key rule, so the startup migration that normalises
            # keys has nothing to rewrite.
            dedupe_key=posting_key(cname, role, url),
            discovered_at=days_ago(days),
            scan_id=scan.id,
        )
        db.add(p)
        postings.append(p)
    db.flush()

    # Two are already acted on, so the page shows all three states at once.
    db.add(JobLead(
        college_id=college.id, posting_id=postings[0].id, status="added",
        actioned_by_id=staff["head"].id, actioned_at=days_ago(1),
    ))
    db.add(JobLead(
        college_id=college.id, posting_id=postings[4].id, status="dismissed",
        actioned_by_id=staff["farah"].id, actioned_at=days_ago(3),
        dismiss_reason="Unverified source and remote-only - not worth chasing.",
    ))
    db.flush()
    say(f"  + {len(postings)} discovered openings from one scan, two already actioned")


NOTIFICATIONS = [
    ("head", "company.review_pending", "high", "Zetwerk is waiting on your review",
     "Arjun Desai added Zetwerk as a lead. Approve it to let outreach start.",
     "/companies", "company"),
    ("head", "company.review_pending", "high", "Juspay is waiting on your review",
     "Farah Khan added Juspay as a lead. Approve it to let outreach start.",
     "/companies", "company"),
    ("head", "daily_update.escalation", "high", "Priya Nair flagged an escalation",
     "Company has gone silent after committing to a date.", "/daily-digest", "daily_update"),
    ("head", "drive.selections", "normal", "Accenture drive closed with 19 selections",
     "19 of 51 applicants were selected. Offers are ready to record.", "/drives", "drive"),
    ("priya", "followup.due", "normal", "3 follow-ups are due this week",
     "Infosys, Cognizant and Accenture have follow-up dates in the next five days.",
     "/hr-contacts", "company"),
]


def seed_notifications(db, college: College, staff: dict) -> None:
    for who, ntype, priority, title, body, link, entity in NOTIFICATIONS:
        db.add(Notification(
            college_id=college.id,
            user_id=staff[who].id,
            actor_id=staff["arjun"].id,
            type=ntype,
            priority=priority,
            title=title,
            body=body,
            link=link,
            entity_type=entity,
            entity_id=None,
            created_at=days_ago(rng.randint(0, 4)),
        ))
    db.flush()
    say(f"  + {len(NOTIFICATIONS)} unread notifications")


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    run_migrations(engine)
    db = SessionLocal()
    try:
        college = db.query(College).filter(College.code == CODE).first()
        if college is not None:
            if "--keep" in sys.argv:
                say(f"college '{CODE}' already exists and --keep was passed; nothing changed.")
                return
            wipe(db, college)
            college.name = COLLEGE_NAME
            college.city = CITY
        else:
            college = College(
                name=COLLEGE_NAME,
                code=CODE,
                city=CITY,
                logo_url=(
                    "https://ui-avatars.com/api/?name=Meridian+Institute"
                    "&background=1E3A8A&color=fff&size=128&bold=true"
                ),
                is_active=True,
            )
            db.add(college)
            db.flush()
            say(f"+ college  {CODE}  {COLLEGE_NAME}")

        college.daily_update_cutoff = "19:00"
        college.daily_update_enabled = True
        college.job_scan_enabled = True
        college.job_scan_focus = (
            "Bengaluru, Chennai and Hyderabad; IT services, product, fintech, "
            "semiconductor and core mechanical; B.E./B.Tech 2026 freshers"
        )

        staff: dict = {}
        for local, name, role, dept in STAFF:
            staff[local] = make_user(db, f"{local}@{CODE}.edu", name, role, college.id, dept)
        say(f"  + {len(staff)} staff accounts (password: {PASSWORD})")

        officers: dict = {}
        for key, (region, sectors, t_companies, t_offers) in OFFICER_PROFILES.items():
            o = PlacementOfficer(
                user_id=staff[key].id,
                college_id=college.id,
                region=region,
                sector_expertise=sectors,
                target_companies=t_companies,
                target_offers=t_offers,
            )
            db.add(o)
            officers[key] = o
        db.flush()
        officers["ramesh"] = None  # a coordinator has no officer profile, by design

        students = seed_students(db, college)
        companies = seed_companies(db, college, officers, staff)
        seed_drives(db, college, companies, students)
        seed_communications(db, college, companies, officers, staff)
        seed_training(db, college, students)
        seed_daily_updates(db, college, officers, staff)
        seed_radar(db, college, staff)
        seed_notifications(db, college, staff)

        db.commit()

        placed = db.query(Student).filter(
            Student.college_id == college.id,
            Student.placement_status == PlacementStatus.PLACED,
        ).count()
        total = db.query(Student).filter(Student.college_id == college.id).count()
        say("")
        say(f"Done. {placed}/{total} students placed.")
        say(f"  http://{CODE}.localhost:5173   head@{CODE}.edu / {PASSWORD}   (placement head)")
        say(f"                                 priya@{CODE}.edu / {PASSWORD}  (placement officer)")
        say(f"                                 CS26014 / {PASSWORD}           (student portal)")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
