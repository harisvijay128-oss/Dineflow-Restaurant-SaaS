"""Reproducible training & evaluation script for DineFlow Review Sentiment Analysis.

Usage:
    python app/ml/train_sentiment.py --csv path/to/reviews.csv

Expected CSV columns:
    text  - review text
    label - POSITIVE | NEUTRAL | NEGATIVE
"""
import argparse
import csv
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

ARTIFACT_PATH = Path(__file__).resolve().parent / "artifacts" / "sentiment_model.joblib"


def train_and_evaluate(csv_path: str) -> dict:
    texts, labels = [], []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            txt = (row.get("text") or "").strip().lower()
            lbl = (row.get("label") or "").strip().upper()
            if txt and lbl in {"POSITIVE", "NEUTRAL", "NEGATIVE"}:
                texts.append(txt)
                labels.append(lbl)

    if len(texts) < 15:
        raise ValueError("Provide at least 15 labeled rows for a meaningful train/test split.")

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )

    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=5000)),
            ("clf", LogisticRegression(max_iter=1000)),
        ]
    )
    pipeline.fit(X_train, y_train)
    preds = pipeline.predict(X_test)

    acc = float(accuracy_score(y_test, preds))
    f1_macro = float(f1_score(y_test, preds, average="macro"))
    report = classification_report(y_test, preds)

    import joblib

    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, ARTIFACT_PATH)

    print(f"Saved model to: {ARTIFACT_PATH}")
    print(f"Accuracy: {acc:.4f} | Macro F1: {f1_macro:.4f}")
    print(report)
    return {"accuracy": acc, "f1_macro": f1_macro, "artifact": str(ARTIFACT_PATH)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="Path to labeled reviews CSV")
    args = parser.parse_args()
    train_and_evaluate(args.csv)
