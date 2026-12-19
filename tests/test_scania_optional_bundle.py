import hashlib
import json

from scripts import scania_deploy_bundle as delivery


def test_optional_artifacts_verified_before_use(tmp_path, monkeypatch):
    assert not delivery.verified_rul(tmp_path)
    folder = tmp_path / "artifacts/scania-rul"
    folder.mkdir(parents=True)
    model = folder / "model.joblib"
    model.write_bytes(b"test bytes, never deserialized")
    raw = json.dumps(
        {"status": "RESEARCH_ONLY", "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest()}
    ).encode()
    (folder / "metadata.json").write_bytes(raw)
    monkeypatch.setattr(delivery, "RUL_META_SHA256", hashlib.sha256(raw).hexdigest())
    assert delivery.verified_rul(tmp_path)
    model.write_bytes(b"corrupt")
    assert not delivery.verified_rul(tmp_path)
