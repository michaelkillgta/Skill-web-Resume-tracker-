import os
import requests
from create_mock_resumes import generate_pdf

def run_tests():
    backend_url = "http://127.0.0.1:8000/api/upload"
    test_dir = "test_anomaly_resumes"
    os.makedirs(test_dir, exist_ok=True)
    
    # 1. Experience-Title Mismatch
    pdf_mismatch = os.path.join(test_dir, "mismatch_lead.pdf")
    generate_pdf(
        pdf_mismatch,
        "Mismatch Lead",
        "mismatch.lead@example.com",
        "A junior developer looking to grow.",
        [{"title": "Lead Principal Architect", "company": "SmallCo", "years": "1.5", "description": "Doing basic tasks."}],
        ["Python"]
    )
    
    # 2. IT Consulting only
    pdf_consulting = os.path.join(test_dir, "consulting_only.pdf")
    generate_pdf(
        pdf_consulting,
        "Consulting Only",
        "consulting.only@example.com",
        "Senior developer specializing in banking clients.",
        [{"title": "Software Engineer", "company": "Tata Consultancy Services (TCS)", "years": "5", "description": "Worked for offshore clients on maintenance."}],
        ["Java", "Spring Boot"]
    )

    # 3. Keyword Stuffing
    pdf_stuffing = os.path.join(test_dir, "keyword_stuffing.pdf")
    generate_pdf(
        pdf_stuffing,
        "Keyword Stuffing",
        "keyword.stuffing@example.com",
        "Junior developer.",
        [{"title": "Software Engineer", "company": "NewCo", "years": "1.0", "description": "Worked on web pages."}],
        ["Python", "Java", "C++", "C#", "Rust", "Go", "Javascript", "Typescript", "HTML", "CSS", "SQL", "Docker", "Kubernetes", "AWS", "FastAPI", "React", "Next.js", "Vue", "Angular"]
    )

    # 4. Notice Period Anomaly
    pdf_notice = os.path.join(test_dir, "notice_anomaly.pdf")
    generate_pdf(
        pdf_notice,
        "Notice Anomaly",
        "notice.anomaly@example.com",
        "Senior backend engineer. Notice period of 200 days required before starting.",
        [{"title": "Senior Engineer", "company": "MidCo", "years": "6", "description": "Developed internal tools."}],
        ["Python", "FastAPI"]
    )

    # 5. Salary range anomaly
    pdf_salary = os.path.join(test_dir, "salary_anomaly.pdf")
    generate_pdf(
        pdf_salary,
        "Salary Anomaly",
        "salary.anomaly@example.com",
        "Senior developer. Expected salary: 30 - 20 LPA.",
        [{"title": "Senior Engineer", "company": "MidCo2", "years": "6", "description": "Developed web applications."}],
        ["Python", "FastAPI"]
    )

    # 6. Skill duration anomaly
    pdf_skill_dur = os.path.join(test_dir, "skill_dur_anomaly.pdf")
    generate_pdf(
        pdf_skill_dur,
        "Skill Duration Anomaly",
        "skill.dur.anomaly@example.com",
        "Developer with 8 years of Python experience.",
        [{"title": "Junior Engineer", "company": "MidCo3", "years": "2.0", "description": "Developed web applications."}],
        ["Python", "FastAPI"]
    )

    # 7. Time-travel anomaly
    pdf_time_travel = os.path.join(test_dir, "time_travel_anomaly.pdf")
    generate_pdf(
        pdf_time_travel,
        "Time Travel Anomaly",
        "time.travel.anomaly@example.com",
        "Worked at Startup 2025 from 2020 to 2022.",
        [{"title": "Software Engineer", "company": "Startup 2025", "years": "2", "description": "Early employee."}],
        ["Python"]
    )

    # Test uploading each
    anomalous_files = [
        ("Experience-Title Mismatch", pdf_mismatch),
        ("IT Consulting Only", pdf_consulting),
        ("Keyword Stuffing", pdf_stuffing),
        ("Notice Period Anomaly", pdf_notice),
        ("Salary Anomaly", pdf_salary),
        ("Skill Duration Anomaly", pdf_skill_dur),
        ("Time-travel Anomaly", pdf_time_travel),
    ]

    for name, filepath in anomalous_files:
        filename = os.path.basename(filepath)
        print(f"\n--- Testing upload of {name} ({filename}) ---")
        try:
            with open(filepath, "rb") as f:
                files = {"file": (filename, f, "application/pdf")}
                response = requests.post(backend_url, files=files, timeout=30.0)
            if response.status_code == 400:
                print(f"[OK] Success: Properly BLOCKED. Reason: {response.json().get('detail')}")
            elif response.status_code == 200:
                print(f"[FAIL] Failure: Allowed ingestion of anomalous resume! Status: 200.")
            else:
                print(f"[WARN] Unexpected Status {response.status_code}: {response.text}")
        except Exception as e:
            print(f"Error testing {name}: {e}")

if __name__ == "__main__":
    run_tests()
