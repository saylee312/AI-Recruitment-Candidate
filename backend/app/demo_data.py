"""Demo job + resumes so the platform can be explored immediately (POST /api/v1/system/seed-demo)."""

DEMO_JOB = {
    "title": "Senior Backend Engineer (Python)", "company": "Northwind Labs", "location": "Bengaluru / Remote (IN)",
    "employment_type": "Full-time", "seniority": "senior",
    "description": ("We are building an AI-native HR platform and need a Senior Backend Engineer to design and scale our "
                    "Python services. You will build REST APIs with FastAPI, model data in MongoDB and PostgreSQL, deploy on AWS "
                    "with Docker and Kubernetes, and help integrate LLM-powered features such as RAG pipelines. "
                    "5+ years of backend experience required. Nice to have: LangChain, Kafka, Redis, Terraform."),
    "responsibilities": ["Design and build scalable REST APIs with FastAPI", "Own data modelling in MongoDB and PostgreSQL",
                         "Containerise and deploy services on AWS using Docker and Kubernetes",
                         "Integrate LLM and RAG features into production services", "Mentor engineers and lead design reviews"],
    "must_have_skills": ["python", "fastapi", "mongodb", "docker", "aws", "rest api", "sql"],
    "nice_to_have_skills": ["langchain", "kafka", "redis", "terraform", "kubernetes"],
    "min_years_experience": 5, "education_level": "bachelor", "domain_keywords": ["backend", "hr tech"],
}

DEMO_RESUMES = [
("aarav_mehta.txt", """AARAV MEHTA
Senior Backend Engineer | Bengaluru, India | aarav.mehta@example.com | +91 98765 43210
Summary: Backend engineer with 8 years of experience building high-throughput Python APIs and data platforms.

EXPERIENCE
Senior Backend Engineer, Lumen Systems  Mar 2020 - Present
- Designed 14 FastAPI microservices handling 4M requests/day on AWS (ECS, S3, Lambda) with Docker and Kubernetes.
- Modelled event data in MongoDB Atlas and PostgreSQL; cut p95 query latency by 55%.
- Built a RAG assistant using LangChain and ChromaDB that reduced support tickets by 30%.
- Led a team of 5 engineers, mentoring and running design reviews. Terraform for infrastructure as code.
Backend Engineer, Brightpath  Jun 2016 - Feb 2020
- Developed REST APIs in Python and Django, Redis caching, Kafka consumers for order events.
- Set up CI/CD with GitHub Actions and pytest suites reaching 92% coverage.

EDUCATION
B.Tech in Computer Science, NIT Trichy, 2016
CERTIFICATIONS: AWS Certified Solutions Architect"""),
("priya_nair.txt", """Priya Nair
priya.nair@example.com | Pune, India
Full-stack developer with 6 years of experience.

EXPERIENCE
Software Engineer, Cloudly  Jan 2019 - Present
- Built backend services in Python using Flask and Django REST framework serving 200k users.
- Worked with PostgreSQL and MySQL, wrote complex SQL reports. Deployed with Docker on AWS EC2.
- Developed React dashboards in JavaScript and TypeScript.
Junior Developer, Webcraft  Jul 2017 - Dec 2018
- Maintained PHP and Python services, wrote unit tests with pytest.

EDUCATION
B.E. Information Technology, Pune University, 2017
SKILLS: Python, Flask, Django, PostgreSQL, Docker, AWS, REST API, React, Git"""),
("rohan_kapoor.txt", """ROHAN KAPOOR
rohan.k@example.com
Data Scientist | 5 years experience

EXPERIENCE
Data Scientist, InsightIQ  Aug 2020 - Present
- Built machine learning models with scikit-learn, XGBoost and PyTorch for churn prediction (AUC 0.91).
- Wrote data pipelines in Python and PySpark; orchestrated with Airflow on GCP and BigQuery.
- Prototype LLM summarisation with LangChain; deployed a FastAPI inference endpoint in Docker.
Analyst, DataNest  Jun 2018 - Jul 2020
- SQL analytics, Tableau dashboards and A/B testing.

EDUCATION
M.Sc. Statistics, University of Delhi, 2018
SKILLS: Python, SQL, pandas, PyTorch, scikit-learn, Spark, Airflow, GCP, FastAPI, Docker"""),
("sneha_iyer.txt", """Sneha Iyer
sneha.iyer@example.com | Chennai
Junior backend developer, 1.5 years experience

EXPERIENCE
Associate Software Engineer, TechBridge  Jan 2025 - Present
- Developing CRUD REST APIs in Python with Flask and MongoDB.
- Writing unit tests and fixing bugs; basic Docker usage.
Intern, StartHub  Jun 2024 - Dec 2024
- Built a small Node.js service and a landing page in HTML and CSS.

EDUCATION
B.Tech Computer Science, VIT Vellore, 2024
SKILLS: Python, Flask, MongoDB, Docker, Git, JavaScript"""),
("vikram_singh.txt", """VIKRAM SINGH
vikram.singh@example.com | Hyderabad
Java Backend Lead - 10 years

EXPERIENCE
Technical Lead, FinServe  Feb 2018 - Present
- Architected Spring Boot microservices on AWS with Kubernetes and Kafka, processing 10M transactions/day.
- Owned Oracle and PostgreSQL schemas, optimised SQL; led a team of 8 engineers.
- Introduced CI/CD with Jenkins and Terraform.
Senior Java Developer, BankTech  Jun 2014 - Jan 2018
- Built REST APIs and batch systems in Java; Redis caching; Docker adoption.

EDUCATION
M.Tech Software Engineering, BITS Pilani, 2014
SKILLS: Java, Spring Boot, Kafka, AWS, Kubernetes, Docker, PostgreSQL, SQL, Terraform, Redis, microservices"""),
("ananya_rao.txt", """Ananya Rao
ananya.rao@example.com | Remote, India
Machine learning engineer focused on LLM applications. 6 years of experience.

EXPERIENCE
ML Engineer, Verbatim AI  Apr 2021 - Present
- Built production RAG systems with LangChain, Groq and OpenAI, vector search on Pinecone and ChromaDB.
- Served models through FastAPI on AWS with Docker; stored documents in MongoDB.
- Implemented LLM evaluation harness; reduced hallucinations by 40%.
Backend Developer, Orbit Labs  Jul 2018 - Mar 2021
- Python REST APIs with Flask, PostgreSQL, Redis; CI/CD with GitHub Actions.

EDUCATION
B.Tech Computer Science, IIIT Hyderabad, 2018
CERTIFICATIONS: DeepLearning.AI LLM Specialisation"""),
("karthik_menon.txt", """Karthik Menon
karthik.menon@example.com
Frontend Engineer, 7 years

EXPERIENCE
Senior Frontend Engineer, PixelWorks  Jan 2019 - Present
- Built design systems and SPAs with React, TypeScript, Next.js, HTML5 and CSS3.
- Led UI team of 4; Figma to production, accessibility audits.
Frontend Developer, AdVista  Jun 2016 - Dec 2018
- Angular and Vue applications, GraphQL clients, Jest unit tests.

EDUCATION
B.Sc Computer Science, Christ University, 2016
SKILLS: React, TypeScript, JavaScript, Angular, Vue, CSS, Figma, Git, Node.js"""),
("meera_joshi.txt", """Meera Joshi
meera.joshi@example.com | Mumbai
Backend engineer. Python developer with 5 years of experience.

EXPERIENCE
Backend Engineer, QuickCart  Sep 2021 - Present
- Developed FastAPI and Python REST services for checkout, with MongoDB and Redis.
- Deployed to AWS using Docker; wrote integration tests with pytest.
Software Developer, Retailio  Aug 2019 - Aug 2021
- Maintained Django applications and SQL reporting on MySQL.
Freelance Developer  Jan 2017 - Jun 2019
- Short Python scripting projects.

EDUCATION
B.Sc Information Technology, Mumbai University, 2016
SKILLS: Python, FastAPI, MongoDB, Docker, AWS, SQL, REST API, Redis, Git"""),
]
