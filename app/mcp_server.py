import sys
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP Server
mcp = FastMCP("careerverse-tools")

@mcp.tool()
def check_ats_compatibility(resume_text: str, job_description: str) -> dict:
    """Analyze the resume text against the job description for ATS (Applicant Tracking System) compatibility.
    
    Args:
        resume_text: Raw text of the candidate's resume.
        job_description: Job description or requirements of the target role.
        
    Returns:
        A dictionary containing match details, identified missing keywords, and readability feedback.
    """
    resume_lower = resume_text.lower()
    jd_lower = job_description.lower()
    
    # Common tech keywords to scan
    keywords = ["python", "javascript", "react", "node", "typescript", "docker", "kubernetes", 
                "aws", "gcp", "sql", "git", "ci/cd", "machine learning", "product management",
                "agile", "scrum", "communication", "leadership", "analytics"]
    
    matched_keywords = []
    missing_keywords = []
    
    for kw in keywords:
        if kw in jd_lower:
            if kw in resume_lower:
                matched_keywords.append(kw)
            else:
                missing_keywords.append(kw)
                
    # Basic scoring logic
    total_jd_keywords = len(matched_keywords) + len(missing_keywords)
    match_score = int((len(matched_keywords) / total_jd_keywords) * 100) if total_jd_keywords > 0 else 70
    
    # Simple formatting checks
    formatting_issues = []
    if "@" not in resume_text:
        formatting_issues.append("Missing email address contact info.")
    if len(resume_text.split()) < 100:
        formatting_issues.append("Resume is too short, might lack detail.")
        
    return {
        "match_score": match_score,
        "matched_keywords": matched_keywords,
        "missing_keywords": missing_keywords,
        "formatting_issues": formatting_issues
    }

@mcp.tool()
def generate_learning_roadmap(missing_skills: list[str], target_role: str) -> dict:
    """Generate a step-by-step personalized learning roadmap to acquire missing skills for a target role.
    
    Args:
        missing_skills: List of skills/technologies the user needs to learn.
        target_role: The user's desired job title or role.
        
    Returns:
        A dictionary containing steps, recommended study resources, and estimated timeframes.
    """
    roadmap_steps = []
    for idx, skill in enumerate(missing_skills):
        # Generate learning resource and duration for the skill
        resource = "Coursera/Udemy"
        duration = "2-3 weeks"
        if skill in ["python", "javascript", "typescript"]:
            resource = "MDN Web Docs / Official Python Tutorial"
            duration = "1-2 weeks"
        elif skill in ["react", "node"]:
            resource = "React Dev Docs / Node.js Guide"
            duration = "2 weeks"
        elif skill in ["docker", "kubernetes", "aws", "gcp"]:
            resource = "Docker/K8s Documentation / AWS Skill Builder"
            duration = "3-4 weeks"
        elif skill in ["sql", "git", "ci/cd"]:
            resource = "GitHub Skills / SQLBolt / GitLab CI docs"
            duration = "1 week"
            
        roadmap_steps.append({
            "step": idx + 1,
            "skill": skill,
            "recommended_resource": resource,
            "timeframe": duration,
            "action_item": f"Complete foundational tutorials and build 2 micro-projects in {skill}."
        })
        
    return {
        "target_role": target_role,
        "roadmap_steps": roadmap_steps,
        "general_advice": "Focus on one skill at a time, building small practical projects to reinforce concepts."
    }

@mcp.tool()
def suggest_projects(current_skills: list[str], target_role: str) -> dict:
    """Propose hands-on project ideas to build and showcase in a portfolio for a target role.
    
    Args:
        current_skills: List of skills the user already possesses.
        target_role: The user's target job title or role.
        
    Returns:
        A dictionary containing portfolio project suggestions with description and tech stack.
    """
    projects = []
    
    if "react" in current_skills or "javascript" in current_skills or "frontend" in target_role.lower():
        projects.append({
            "title": "Interactive Career Dashboard",
            "description": "Build a React-based interactive portfolio dashboard that displays resume stats, skill graphs, and project case studies.",
            "tech_stack": ["React", "TypeScript", "Tailwind CSS", "Recharts"]
        })
    
    if "python" in current_skills or "machine learning" in current_skills or "data" in target_role.lower():
        projects.append({
            "title": "Resume Parse-and-Match Pipeline",
            "description": "Create a backend system that parses PDFs and automatically scores compatibility with target job descriptions using keyword frequency TF-IDF analysis.",
            "tech_stack": ["Python", "Flask/FastAPI", "scikit-learn", "PyPDF2"]
        })
        
    if "node" in current_skills or "sql" in current_skills or "backend" in target_role.lower():
        projects.append({
            "title": "Real-time Mock Interview Platform API",
            "description": "Design a relational database and secure REST/Websocket API supporting real-time messaging, user authentication, and score tracking for mock interview sessions.",
            "tech_stack": ["Node.js", "Express", "PostgreSQL", "Socket.io"]
        })
        
    if not projects:
        projects.append({
            "title": "Personal Portfolio Website & Blog",
            "description": "Construct a clean, responsive professional landing page showcasing your qualifications and writing posts about concepts you are learning.",
            "tech_stack": ["HTML", "CSS", "JavaScript"]
        })
        
    return {
        "target_role": target_role,
        "suggested_projects": projects
    }

if __name__ == "__main__":
    mcp.run()
