import pandas as pd
import numpy as np

np.random.seed(42)
N = 1000  # smaller = easier to understand and explain

communities = ["Marathi", "Gujarati", "Punjabi", "Bengali", "Tamil"]
weights     = [0.30, 0.25, 0.20, 0.15, 0.10]  # intentional imbalance — bias source 1

genders     = ["M", "F"]
education   = ["Bachelor's", "Master's", "MBA", "PhD"]
occupations = ["Engineer", "Doctor", "Teacher", "Business", "Government"]
cities      = ["Mumbai", "Pune", "Delhi", "Bengaluru", "Chennai"]

def generate_profile(uid):
    gender = np.random.choice(genders)
    age = int(np.clip(np.random.normal(28 if gender == "M" else 25, 4), 21, 40))
    community = np.random.choice(communities, p=weights)
    edu = np.random.choice(education)
    occ = np.random.choice(occupations)
    city = np.random.choice(cities)
    
    # income self-reported — people round to nearest 5 (bias source 2)
    raw_income = np.random.uniform(4, 30)
    income = round(raw_income / 5) * 5
    
    has_photo = np.random.random() < 0.6
    # photo profiles get 3x more clicks (bias source 3)
    click_score = round(np.random.exponential(2) * (3.0 if has_photo else 1.0), 2)
    
    return {
        "uid": f"UID{uid:04d}",
        "gender": gender,
        "age": age,
        "community": community,
        "education": edu,
        "occupation": occ,
        "city": city,
        "income_lpa": income,
        "has_photo": has_photo,
        "click_score": min(click_score, 15.0)
    }

profiles = pd.DataFrame([generate_profile(i) for i in range(1, N+1)])
profiles.head()
