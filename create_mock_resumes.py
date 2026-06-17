import os
import sys
import subprocess

def install_and_import(package):
    try:
        __import__(package)
    except ImportError:
        print(f"Installing {package} for generating mock PDFs...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", package])

# Make sure reportlab is installed
install_and_import("reportlab")

from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

def generate_pdf(filename, name, email, summary, work_experience, skills):
    doc = SimpleDocTemplate(filename, pagesize=letter, rightMargin=54, leftMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor='#1e293b',
        spaceAfter=12
    )
    
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor='#64748b',
        spaceAfter=20
    )
    
    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        textColor='#4f46e5',
        spaceBefore=12,
        spaceAfter=6
    )
    
    body_style = ParagraphStyle(
        'Body',
        parent=styles['BodyText'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor='#334155',
        spaceAfter=8
    )
    
    story = []
    
    # Header
    story.append(Paragraph(name, title_style))
    story.append(Paragraph(f"Email: {email} | Location: Remote", subtitle_style))
    
    # Summary
    story.append(Paragraph("Professional Summary", heading_style))
    story.append(Paragraph(summary, body_style))
    story.append(Spacer(1, 10))
    
    # Experience
    story.append(Paragraph("Work Experience", heading_style))
    for job in work_experience:
        role_text = f"<b>{job['title']}</b> - {job['company']} ({job['years']} years)"
        story.append(Paragraph(role_text, body_style))
        story.append(Paragraph(job['description'], body_style))
        story.append(Spacer(1, 6))
        
    story.append(Spacer(1, 10))
    
    # Skills
    story.append(Paragraph("Technical Skills", heading_style))
    story.append(Paragraph(", ".join(skills), body_style))
    
    doc.build(story)
    print(f"Generated PDF: {filename}")

if __name__ == "__main__":
    output_dir = "test_resumes"
    os.makedirs(output_dir, exist_ok=True)
    
    # Resume 1: Backend Wizard
    generate_pdf(
        os.path.join(output_dir, "alex_rivera_backend.pdf"),
        "Alex Rivera",
        "alex.rivera@backendwizard.io",
        "Experienced Senior Backend Engineer specializing in heavy load scalability, database architecture, and building performant APIs.",
        [
            {
                "title": "Senior Backend Engineer",
                "company": "DataScale Systems",
                "years": "5",
                "description": "Architected high-velocity data pipelines. Configured Docker files and managed Kubernetes deployments. Built highly concurrent microservices using Python and FastAPI."
            }
        ],
        ["Python", "FastAPI", "SQL", "PostgreSQL", "Docker", "Redis", "Kubernetes", "Git"]
    )
    
    # Resume 2: Mobile Page Master
    generate_pdf(
        os.path.join(output_dir, "chloe_chen_frontend.pdf"),
        "Chloe Chen",
        "chloe.chen@mobilepagemaster.com",
        "Creative Frontend Developer and mobile page master passionate about building pretty pages and interactive user flows.",
        [
            {
                "title": "Frontend Developer",
                "company": "AppCraft Studio",
                "years": "3",
                "description": "Designed beautiful wireframes and interactive mockups in Figma. Implemented clean cross-platform phone applications using Flutter and React Native. Developed custom responsive websites using CSS and Javascript."
            }
        ],
        ["UI/UX", "Figma", "Flutter", "React Native", "Javascript", "HTML", "CSS", "Tailwind"]
    )
    
    # Resume 3: Data Science Guru
    generate_pdf(
        os.path.join(output_dir, "marcus_vance_datascience.pdf"),
        "Marcus Vance",
        "marcus.vance@datascienceguru.net",
        "Machine Learning Specialist and Data Science guru focused on predictive modeling, semantic retrieval, and deep learning architectures.",
        [
            {
                "title": "Data Scientist",
                "company": "BrainWave AI",
                "years": "4",
                "description": "Developed and deployed neural network classifiers using PyTorch and TensorFlow. Handled large datasets with Pandas and NumPy. Implemented scikit-learn models for customer clustering."
            }
        ],
        ["Python", "PyTorch", "SQL", "Pandas", "NumPy", "Scikit-Learn", "TensorFlow", "Git"]
    )
    
    print("All mock resumes generated successfully inside the 'test_resumes' directory.")
