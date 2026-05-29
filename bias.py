from shaadi import profiles
import pandas as pd
import numpy as np
print("BIAS 1: Community Distribution")
comm_dist = profiles["community"].value_counts(normalize=True).round(3) * 100
print(comm_dist)
print(f"\nTop 2 communities = {comm_dist.head(2).sum():.1f}% of data")
print("Problem: recommender will suggest these communities way more often\n")

# Bias 2: Income rounding
print(" BIAS 2: Income Reporting")
pct_rounded = (profiles["income_lpa"] % 5 == 0).mean() * 100
print(f"{pct_rounded:.1f}% of incomes are multiples of 5")
print("Problem: self-reported income is inflated, can't use raw value\n")

# Bias 3: Photo popularity skew
print("=== BIAS 3: Photo vs No-Photo Click Scores ===")
photo_avg = profiles.groupby("has_photo")["click_score"].mean().round(2)
print(photo_avg)
ratio = photo_avg[True] / photo_avg[False]
print(f"\nPhoto profiles get {ratio:.1f}x more clicks")
print("Problem: popular profiles dominate rankings unfairly")

from sklearn.preprocessing import LabelEncoder, MinMaxScaler
from sklearn.metrics.pairwise import cosine_similarity

# FEATURE ENGINEERIN

def build_features(df):
    df = df.copy()
    
    df["income_band"] = pd.cut(
        df["income_lpa"],
        bins=[0, 5, 10, 15, 25, 50],
        labels=[0, 1, 2, 3, 4]
    ).astype(int)
    
    le = LabelEncoder()
    for col in ["gender", "community", "education", "occupation", "city"]:
        df[col+"_enc"] = le.fit_transform(df[col])
    
    scaler = MinMaxScaler()
    num_cols = ["age", "income_band"]
    df[num_cols] = scaler.fit_transform(df[num_cols])
    
    feature_cols = [c+"_enc" for c in ["gender","community","education","occupation","city"]] + num_cols
    return df, np.array(df[feature_cols], dtype=np.float32)

df_enc, features = build_features(profiles)
sim_matrix = cosine_similarity(features)

def recommend(uid, top_n=5, rerank=True):
    idx = profiles.index[profiles["uid"] == uid][0]
    scores = sim_matrix[idx].copy()
    scores[idx] = -1  # exclude self
    
    if rerank:
        # penalise popular profiles so they don't dominate
        penalty = profiles["click_score"] / profiles["click_score"].max() * 0.15
        scores = scores - penalty.values
    
    top_idx = np.argsort(scores)[::-1][:top_n]
    result = profiles.iloc[top_idx][["uid","gender","age","community","education","city"]].copy()
    result["score"] = scores[top_idx].round(4)
    return result

# test it
print(recommend("UID0001"))

# RERANKING IMPACT
print("\n=== RERANKING IMPACT ===")

sample_uids = profiles["uid"].sample(50, random_state=42).tolist()
before, after = [], []

for uid in sample_uids:
    b = recommend(uid, top_n=10, rerank=False)["community"].nunique()
    a = recommend(uid, top_n=10, rerank=True)["community"].nunique()
    before.append(b)
    after.append(a)

print(f"Avg unique communities before rerank: {np.mean(before):.2f}")
print(f"Avg unique communities after rerank:  {np.mean(after):.2f}")
print("Higher = more diverse = less bias")