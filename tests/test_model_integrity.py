"""Regression tests for ML artifact SHA-256 verification and production config hardening."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from backend.config import Settings
from backend.main import validate_security_configuration
from src.ml.predict import CLASSIFIER_PATH, VECTORIZER_PATH, FakeNewsScreeningModel


def test_default_model_artifacts_pass_sha256_verification():
    """Repository model artifacts must pass manifest SHA-256 verification."""
    model = FakeNewsScreeningModel()
    assert model.is_ready is True
    assert model.integrity_verified is True
    assert model.model_version == "liar-tfidf-logreg-v1.0"


def test_tampered_model_artifact_fails_closed(tmp_path: Path):
    """Any byte modification to a model artifact must fail SHA-256 verification and refuse to load."""
    vec_copy = tmp_path / "tfidf_vectorizer.joblib"
    clf_copy = tmp_path / "classifier.joblib"
    manifest_copy = tmp_path / "manifest.json"

    shutil.copy2(VECTORIZER_PATH, vec_copy)
    shutil.copy2(CLASSIFIER_PATH, clf_copy)
    shutil.copy2("models/manifest.json", manifest_copy)

    # Tamper with classifier bytes
    with open(clf_copy, "ab") as f:
        f.write(b"\x00tamper")

    model = FakeNewsScreeningModel(
        vectorizer_path=str(vec_copy),
        classifier_path=str(clf_copy),
        manifest_path=str(manifest_copy),
        verify_checksum=True,
    )
    assert model.is_ready is False
    assert model.integrity_verified is False


def test_missing_manifest_fails_closed(tmp_path: Path):
    """When verify_checksum=True and manifest.json is missing, model loading must fail closed."""
    vec_copy = tmp_path / "tfidf_vectorizer.joblib"
    clf_copy = tmp_path / "classifier.joblib"
    shutil.copy2(VECTORIZER_PATH, vec_copy)
    shutil.copy2(CLASSIFIER_PATH, clf_copy)

    model = FakeNewsScreeningModel(
        vectorizer_path=str(vec_copy),
        classifier_path=str(clf_copy),
        manifest_path=str(tmp_path / "missing_manifest.json"),
        verify_checksum=True,
    )
    assert model.is_ready is False
    assert model.integrity_verified is False


def test_unexpected_artifact_class_rejected(tmp_path: Path):
    """Manifest class-name enforcement rejects swapped/unexpected pickled object types."""
    vec_copy = tmp_path / "tfidf_vectorizer.joblib"
    clf_copy = tmp_path / "classifier.joblib"
    shutil.copy2(VECTORIZER_PATH, vec_copy)
    shutil.copy2(CLASSIFIER_PATH, clf_copy)

    manifest_data = json.loads(Path("models/manifest.json").read_text(encoding="utf-8"))
    manifest_data["artifacts"]["classifier.joblib"]["expected_class"] = "NotARealEstimator"
    bad_manifest = tmp_path / "manifest.json"
    bad_manifest.write_text(json.dumps(manifest_data), encoding="utf-8")

    model = FakeNewsScreeningModel(
        vectorizer_path=str(vec_copy),
        classifier_path=str(clf_copy),
        manifest_path=str(bad_manifest),
        verify_checksum=True,
    )
    assert model.is_ready is False
    assert model.integrity_verified is False


def test_production_rejects_app_debug_and_wildcard_cors():
    """Production configuration must fail closed when APP_DEBUG=true or CORS_ORIGINS includes '*'."""
    with pytest.raises(RuntimeError, match="APP_DEBUG"):
        validate_security_configuration(
            Settings(
                APP_ENV="production",
                APP_DEBUG=True,
                ADMIN_API_KEY="a" * 24,
            )
        )

    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_security_configuration(
            Settings(
                APP_ENV="production",
                APP_DEBUG=False,
                ADMIN_API_KEY="a" * 24,
                CORS_ORIGINS=["*"],
            )
        )
