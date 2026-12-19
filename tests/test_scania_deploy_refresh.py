from scripts import scania_deploy as deploy


def test_prepare_refreshes_existing_image(tmp_path, monkeypatch):
    state = tmp_path / "artifacts" / "deployment"
    state.mkdir(parents=True)

    env = state / ".env"
    token = state / ".scania-approver-token"
    override = state / "override.yaml"

    env.write_text("TEST_CONFIG=preserved\n", encoding="utf-8")
    token.write_text("test-token", encoding="utf-8")
    override.write_text(
        "services:\n  scania-api:\n    image: scania-deployment:old\n",
        encoding="utf-8",
    )

    (tmp_path / "docker-compose.yml").write_text(
        "services:\n  scania-api:\n    build: .\n    env_file: [.env]\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(deploy, "ROOT", tmp_path)
    monkeypatch.setattr(deploy, "STATE", state)
    monkeypatch.setattr(deploy, "IMAGE", "scania-deployment:new")
    monkeypatch.setattr(deploy, "run", lambda *a, **kw: "")

    deploy.prepare()

    content = override.read_text(encoding="utf-8")

    assert "image: scania-deployment:new" in content
    assert "scania-deployment:old" not in content
    assert "127.0.0.1:18002:8000" in content
    assert env.read_text(encoding="utf-8") == "TEST_CONFIG=preserved\n"
    assert token.read_text(encoding="utf-8") == "test-token"

    deploy.prepare()

    assert override.read_text(encoding="utf-8") == content
