"""
Agent 4 — Risk Detection & Early Warning Agent (v3)
Models: Isolation Forest + XGBoost Classifier + Calibrated Threshold Risk
Risk Levels: safe / moderate / high / critical
"""
import numpy as np
import joblib
import os
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)
MODELS_DIR = os.path.join(os.path.dirname(__file__), "../models")
os.makedirs(MODELS_DIR, exist_ok=True)

RISK_THRESHOLDS = {
    "safe": (0.00, 0.30),
    "moderate": (0.31, 0.60),
    "high": (0.61, 0.80),
    "critical": (0.81, 1.00),
}

ALERT_TEMPLATES = {
    "student": {
        "safe": "Your academic performance is on track. Keep it up!",
        "moderate": "⚠️ Your performance needs attention. Review weak subjects and improve attendance.",
        "high": "🚨 HIGH RISK: Immediate action needed. Contact your faculty advisor.",
        "critical": "🔴 CRITICAL: Academic intervention required urgently. Report to HOD.",
    },
    "faculty": {
        "safe": "Student {name} is performing well — no intervention needed.",
        "moderate": "⚠️ Student {name} showing moderate risk. Schedule a counselling session.",
        "high": "🚨 Student {name} is HIGH RISK. Please arrange remedial classes and alert parents.",
        "critical": "🔴 CRITICAL: Student {name} requires immediate departmental intervention.",
    },
    "parent": {
        "safe": "Your ward {name} is performing satisfactorily.",
        "moderate": "⚠️ Your ward {name} needs improvement in academics. Please motivate them.",
        "high": "🚨 Your ward {name} is at high academic risk. Please meet the faculty advisor.",
        "critical": "🔴 URGENT: Your ward {name} is critically at risk. Immediate meeting with HOD required.",
    },
}


class RiskWarningAgent:
    def __init__(self):
        self.iso_forest = None
        self.xgb_classifier = None
        self.label_encoder = None
        self.feature_names: List[str] = []
        self.is_trained = False

    @staticmethod
    def compute_risk_probability(features: Dict[str, float]) -> float:
        score = 0.0
        gpa = float(features.get("sgpa", features.get("prev_sgpa", features.get("cgpa", 6.5))))
        if gpa <= 4.0 and features.get("scale", 10.0) == 4.0:
            gpa = gpa * 2.5
        att = float(features.get("attendance_pct", 75.0))
        back = float(features.get("backlogs", features.get("backlog_count", 0.0)))
        asgn = float(features.get("assignment_rate", 0.8))
        if asgn > 1.0:
            asgn = asgn / 100.0
        mom = float(features.get("performance_delta", 0.0))
        study = float(features.get("study_hours_per_week", 15.0))

        if gpa < 5.0:
            score += 40
        elif gpa < 6.0:
            score += 30
        elif gpa < 7.0:
            score += 20
        elif gpa < 8.0:
            score += 10

        if att < 55:
            score += 25
        elif att < 65:
            score += 18
        elif att < 75:
            score += 10
        elif att < 85:
            score += 5

        score += min(back * 4.0, 20.0)

        if asgn < 0.5:
            score += 10
        elif asgn < 0.7:
            score += 6
        elif asgn < 0.85:
            score += 3

        if mom < -0.5:
            score += 5
        elif mom < -0.2:
            score += 3

        if study < 5:
            score += 5
        elif study < 10:
            score += 3

        return min(score / 100.0, 1.0)

    @staticmethod
    def probability_to_level(prob: float) -> str:
        if prob <= 0.30:
            return "safe"
        if prob <= 0.60:
            return "moderate"
        if prob <= 0.80:
            return "high"
        return "critical"

    def train(self, X: np.ndarray, y_prob: np.ndarray, feature_names: Optional[List[str]] = None) -> Dict:
        from sklearn.ensemble import IsolationForest
        import xgboost as xgb
        from sklearn.preprocessing import LabelEncoder

        self.feature_names = list(feature_names) if feature_names else []
        self.iso_forest = IsolationForest(contamination=0.12, random_state=42, n_jobs=-1)
        self.iso_forest.fit(X)

        y_class = np.digitize(y_prob, [0.30, 0.60, 0.80])
        self.label_encoder = LabelEncoder()
        y_encoded = self.label_encoder.fit_transform(y_class)
        n_classes = len(self.label_encoder.classes_)
        xgb_kwargs: Dict[str, Any] = {
            "n_estimators": 200,
            "max_depth": 5,
            "learning_rate": 0.05,
            "random_state": 42,
            "n_jobs": -1,
            "verbosity": 0,
        }
        if n_classes <= 2:
            xgb_kwargs["objective"] = "binary:logistic"
        else:
            xgb_kwargs["objective"] = "multi:softprob"
            xgb_kwargs["num_class"] = n_classes
        self.xgb_classifier = xgb.XGBClassifier(**xgb_kwargs)
        self.xgb_classifier.fit(X, y_encoded)
        self.is_trained = True

        joblib.dump(self.iso_forest, os.path.join(MODELS_DIR, "iso_forest_v3.pkl"))
        joblib.dump(
            {"classifier": self.xgb_classifier, "label_encoder": self.label_encoder, "feature_names": self.feature_names},
            os.path.join(MODELS_DIR, "risk_classifier_v3.pkl"),
        )
        return {"status": "trained", "samples": len(X)}

    def predict_risk(
        self,
        features: Dict[str, float],
        student_name: str = "Student",
        use_model: bool = False,
        X_scaled: Optional[np.ndarray] = None,
        calibrated_prob: Optional[float] = None,
    ) -> Dict[str, Any]:
        prob = float(calibrated_prob) if calibrated_prob is not None else self.compute_risk_probability(features)
        level = self.probability_to_level(prob)

        anomaly_score = -1.0
        if self.iso_forest is not None and use_model and X_scaled is not None:
            x_in = X_scaled.reshape(1, -1)
            expected_n = getattr(self.iso_forest, "n_features_in_", x_in.shape[1])
            if x_in.shape[1] == expected_n:
                anomaly_score = float(self.iso_forest.decision_function(x_in)[0])
            else:
                logger.warning(f"[RiskAgent] IsolationForest expects {expected_n} features, got {x_in.shape[1]}; skipping anomaly score")

        factors = self._identify_key_factors(features)
        alerts = {
            atype: ALERT_TEMPLATES[atype][level].format(name=student_name)
            for atype in ["student", "faculty", "parent"]
        }

        return {
            "risk_probability": round(prob, 4),
            "is_calibrated_probability": calibrated_prob is not None,
            "risk_level": level,
            "risk_percentage": round(prob * 100.0, 1),
            "anomaly_score": round(anomaly_score, 4),
            "key_factors": factors,
            "alerts": alerts,
            "risk_threshold": RISK_THRESHOLDS[level],
        }

    @staticmethod
    def _identify_key_factors(features: Dict) -> Dict[str, List]:
        pos, neg = [], []
        checks = [
            ("attendance_pct", lambda v: v >= 85, "+Attendance above threshold", "-Low attendance risk"),
            ("assignment_rate", lambda v: v >= 0.8, "+Good assignment completion", "-Poor assignment rate"),
            ("study_hours_per_week", lambda v: v >= 15, "+Adequate study hours", "-Insufficient study time"),
            ("backlogs", lambda v: v == 0, "+No backlogs", "-Backlog burden"),
            ("lms_login_frequency", lambda v: v >= 10, "+Active LMS engagement", "-Low LMS activity"),
            ("hackathon_count", lambda v: v >= 1, "+Technical engagement", ""),
            ("online_course_completion_pct", lambda v: v >= 60, "+Online learning", "-Low online completion"),
        ]
        for key, cond, p_msg, n_msg in checks:
            if key in features:
                if cond(features[key]):
                    if p_msg:
                        pos.append(p_msg)
                else:
                    if n_msg:
                        neg.append(n_msg)
        return {"positive": pos[:5], "negative": neg[:5]}

    def batch_predict(self, students: List[Dict]) -> List[Dict]:
        return [
            {"student_id": s.get("id"), **self.predict_risk(s, s.get("name", "Student"))}
            for s in students
        ]

    def load(self):
        iso_p = os.path.join(MODELS_DIR, "iso_forest_v3.pkl")
        if not os.path.exists(iso_p):
            iso_p = os.path.join(MODELS_DIR, "iso_forest_v2.pkl")
        xgb_p = os.path.join(MODELS_DIR, "risk_classifier_v3.pkl")
        if os.path.exists(iso_p):
            self.iso_forest = joblib.load(iso_p)
        if os.path.exists(xgb_p):
            bundle = joblib.load(xgb_p)
            if isinstance(bundle, dict):
                self.xgb_classifier = bundle.get("classifier")
                self.label_encoder = bundle.get("label_encoder")
                self.feature_names = bundle.get("feature_names", [])
            else:
                self.xgb_classifier = bundle
        self.is_trained = bool(self.iso_forest or self.xgb_classifier)
        return self
