from app.services.resume_parser import heuristic_profile


def test_education_dates_are_not_counted_as_work_experience():
    resume = """Candidate Example
Data Science & AI Intern
PROFESSIONAL EXPERIENCE
Data Science Intern | Jan 2024 - Jan 2025
Built data analysis workflows.
EDUCATION
B.Tech Computer Science | Aug 2020 - May 2026
"""

    profile = heuristic_profile(resume)

    assert profile["total_years_experience"] == 1.0
    assert len(profile["experience"]) == 1
    assert profile["experience"][0]["title"] == "Data Science Intern"


def test_year_only_ranges_do_not_consume_company_name_or_double_year_duration():
    resume = """Candidate Example
WORK EXPERIENCE
Data Science & AI Intern | CodeSpyder Technologies Sep 2025 - Mar 2026
CSR Coordinator | Tata Motors 2024 - 2025
Intern | L&D Info Tech Jun 2023 - Jul 2023
EDUCATION
Diploma in Computer Science | 2021 - 2024
"""

    profile = heuristic_profile(resume)
    csr_role = profile["experience"][1]

    assert (csr_role["title"], csr_role["company"]) == ("CSR Coordinator", "Tata Motors")
    assert (csr_role["start"], csr_role["end"]) == ("2024", "2025")
    assert profile["total_years_experience"] == 1.6
