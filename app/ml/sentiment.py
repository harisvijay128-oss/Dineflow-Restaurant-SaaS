"""NLP Sentiment Analysis inference wrapper (Scikit-learn TF-IDF + Logistic Regression).

NOTE: Never claim high accuracy without training & evaluating on a real labeled dataset
using `app/ml/train_sentiment.py`. If no saved joblib model exists, this falls back to a
transparent lexicon baseline labeled as 'BASELINE_LEXICON'.
"""
from pathlib import Path

ARTIFACT_PATH = Path(__file__).resolve().parent / "artifacts" / "sentiment_model.joblib"

_POSITIVE_WORDS = {
    "good", "great", "amazing", "excellent", "delicious", "tasty", "fresh", "love",
    "friendly", "fast", "clean", "best", "awesome", "wonderful", "perfect", "crispy",
}
_NEGATIVE_WORDS = {
    "bad", "worst", "terrible", "awful", "cold", "slow", "rude", "dirty", "late",
    "bland", "stale", "poor", "overpriced", "horrible", "disappointing", "raw",
}

_cached_model = None


def _load_model():
    global _cached_model
    if _cached_model is not None:
        return _cached_model
    if ARTIFACT_PATH.exists():
        import joblib

        _cached_model = joblib.load(ARTIFACT_PATH)
        return _cached_model
    return None


def analyze_sentiment(text: str) -> dict:
    """Return {'label': 'POSITIVE'|'NEUTRAL'|'NEGATIVE', 'score': float, 'source': str}."""
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return {"label": "NEUTRAL", "score": 0.5, "source": "EMPTY_INPUT"}

    model = _load_model()
    if model is not None:
        pred = model.predict([cleaned])[0]
        score = 0.0
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba([cleaned])[0]
            score = float(max(probs))
        return {"label": str(pred).upper(), "score": round(score, 3), "source": "SKLEARN_MODEL"}

    # Transparent baseline lexicon fallback (with simple negation handling)
    tokens = [tok.strip(".,!?;:\"'()") for tok in cleaned.split()]
    pos = 0
    neg = 0
    for i, tok in enumerate(tokens):
        negated = i > 0 and tokens[i - 1] in {"not", "no", "never", "wasn't", "isn't", "dont"}
        if tok in _POSITIVE_WORDS:
            if negated:
                neg += 1
            else:
                pos += 1
        elif tok in _NEGATIVE_WORDS:
            if negated:
                pos += 1
            else:
                neg += 1

    if pos > neg:
        conf = min(0.95, 0.55 + 0.1 * (pos - neg))
        return {"label": "POSITIVE", "score": round(conf, 3), "source": "BASELINE_LEXICON"}
    if neg > pos:
        conf = min(0.95, 0.55 + 0.1 * (neg - pos))
        return {"label": "NEGATIVE", "score": round(conf, 3), "source": "BASELINE_LEXICON"}
    return {"label": "NEUTRAL", "score": 0.5, "source": "BASELINE_LEXICON"}
