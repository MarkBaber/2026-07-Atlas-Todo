"""Pin the settings page (FE-08) to the API contract. No JS runtime is available, so these read text."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
APP = (FRONTEND / "static" / "js" / "app.js").read_text(encoding="utf-8")
SET = (FRONTEND / "static" / "js" / "settings.js").read_text(encoding="utf-8")
CSS = (FRONTEND / "static" / "css" / "style.css").read_text(encoding="utf-8")
INDEX = (FRONTEND / "index.html").read_text(encoding="utf-8")
PREFS = json.loads((ROOT / "contracts" / "schemas" / "prefs.json").read_text(encoding="utf-8"))
CORR = json.loads((ROOT / "contracts" / "schemas" / "token_correction.json").read_text(encoding="utf-8"))


def test_index_has_settings_view_and_script_after_app():
    assert 'id="settings-view"' in INDEX
    assert INDEX.index("static/js/app.js") < INDEX.index("static/js/settings.js")
    for name in ("app.js", "token_widget.js", "dashboard.js", "achievements.js", "settings.js"):
        assert f"static/js/{name}" in INDEX


def test_settings_shown_only_on_settings_route():
    assert 'body[data-route="settings"] #settings-view' in CSS


def test_api_wrappers_use_contract_operations():
    assert "call('getPrefs')" in APP
    assert "call('updatePrefs', { body })" in APP
    assert "call('createTokenCorrection', { body })" in APP
    assert "getPrefs: ['GET', '/api/prefs']" in APP
    assert "updatePrefs: ['PATCH', '/api/prefs']" in APP
    assert "createTokenCorrection: ['POST', '/api/tokens/ledger/correction']" in APP


def test_form_covers_every_pref_field_and_toggle():
    for field in PREFS["properties"]:
        assert field in SET or field.replace("_", "-") in INDEX
    for key in PREFS["properties"]["notifications"]["properties"]:
        assert f"'{key}'" in SET
        assert f'id="pref-notify-{key}"' in INDEX
    for el in ("pref-scan-roots", "pref-token-budget", "pref-gamification", "correction-delta", "correction-reason"):
        assert f'id="{el}"' in INDEX


def test_correction_body_matches_contract():
    assert set(CORR["required"]) == {"delta", "reason"}
    assert "createTokenCorrection({ delta: value, reason: why })" in SET
    assert "value === 0" in SET
    assert str(CORR["properties"]["reason"]["maxLength"]) in SET
    assert 'maxlength="80"' in INDEX


def test_errors_come_from_problem_json_and_are_shown_as_text():
    assert "err.problem" in SET
    assert "errorBox.textContent = describeError(err)" in SET
    assert "role=\"alert\"" in INDEX


def test_settings_safe_and_store_free():
    assert "innerHTML" not in SET
    assert "fetch(" not in SET
    assert "commit(" not in SET
    assert "localStorage" not in SET and "sessionStorage" not in SET
    assert "preventDefault()" in SET
    assert "api.updatePrefs(body)" in SET
