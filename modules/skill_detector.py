def detect_skills(analysis_result):

    skills = []

    if analysis_result["status"] != "success":
        return skills

    imports = analysis_result["imports"]
    functions = analysis_result["functions"]
    classes = analysis_result["classes"]

    # Data analysis
    if "pandas" in imports:
        skills.append("Data Analysis")

    # Numerical computing
    if "numpy" in imports:
        skills.append("Numerical Computing")

    # Data visualization
    if any(lib in imports for lib in ["matplotlib", "seaborn", "plotly"]):
        skills.append("Data Visualization")

    # Web development
    if any(lib in imports for lib in ["flask", "django", "fastapi"]):
        skills.append("Web Development")

    # Machine learning
    if any(lib in imports for lib in ["sklearn", "tensorflow", "torch"]):
        skills.append("Machine Learning")

    # Object-oriented programming
    if classes:
        skills.append("Object-Oriented Programming")

    # Modular programming
    if functions:
        skills.append("Modular Programming")

    return skills
