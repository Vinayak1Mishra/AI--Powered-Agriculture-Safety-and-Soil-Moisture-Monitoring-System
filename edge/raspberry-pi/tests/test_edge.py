import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agrisense_node as node  # noqa: E402

cv2 = pytest.importorskip("cv2")
import vision_node as vision  # noqa: E402


def test_soil_percent_maps_and_rejects_faults():
    assert node.soil_percent(2.60, 2.60, 1.20) == 0.0
    assert node.soil_percent(1.20, 2.60, 1.20) == 100.0
    assert node.soil_percent(1.90, 2.60, 1.20) == 50.0
    assert node.soil_percent(0.0, 2.60, 1.20) is None and node.soil_percent(3.3, 2.60, 1.20) is None and node.soil_percent(None, 2.6, 1.2) is None
    assert node.soil_percent(0.8, 2.60, 1.20) == 100.0               # wetter than the calibration: clamped


def test_payload_leaves_out_what_could_not_be_read():
    assert node.build_payload(41.5, 29.3, 58.0, 0) == {"moisture": 41.5, "temperature": 29.3, "humidity": 58.0, "fire": 0}
    assert node.build_payload(None, float("nan"), 40, True) == {"humidity": 40.0, "fire": 1}


def test_failsafe_rules():
    assert node.failsafe_reason(False, 1e9, 0, 0, 10, 120) is None
    assert node.failsafe_reason(True, 1000, 900, 800, 10, 120) is None
    assert "no answer" in node.failsafe_reason(True, 1000, 100, 100, 10, 120)
    assert "run limit" in node.failsafe_reason(True, 8000, 7990, 100, 10, 120)


def test_env_file_does_not_override_real_environment(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('AGRISENSE_URL="https://x.example"  # site\nAGRISENSE_KEY=ag_abc\n')
    monkeypatch.setenv("AGRISENSE_KEY", "from-env")
    monkeypatch.delenv("AGRISENSE_URL", raising=False)
    node.load_env(str(f))
    import os
    assert os.environ["AGRISENSE_URL"] == "https://x.example" and os.environ["AGRISENSE_KEY"] == "from-env"


def test_simulated_sensors_stay_physical():
    s = node.SimSensors()
    for _ in range(200):
        r = s.read()
        assert 0 <= r["moisture"] <= 100 and -20 <= r["temperature"] <= 70 and 0 <= r["humidity"] <= 100 and r["fire"] == 0


def _picture(color_bgr, size=(240, 320)):
    img = np.zeros((*size, 3), np.uint8)
    img[:] = color_bgr
    return img


def test_fire_colour_test():
    flame = _picture((0, 120, 255))                                   # bright orange in BGR
    grass = _picture((40, 140, 40))
    assert vision.fire_fraction(flame) > vision.FIRE_FRACTION
    assert vision.fire_fraction(grass) < vision.FIRE_FRACTION


def test_a_single_odd_frame_is_not_an_alarm():
    d = vision.Debounce(3)
    assert [d.update(x) for x in (True, True, False, True, True, True)] == [False, False, False, False, False, True]


def test_report_payload_only_when_something_is_confirmed():
    raw = {"fire": False, "animal": 2, "bird": 0, "intruder": False}
    assert vision.report_payload(raw, {"fire": False, "animal": False, "bird": False, "intruder": False}) is None
    p = vision.report_payload(raw, {"fire": False, "animal": True, "bird": False, "intruder": False})
    assert p == {"source": "vision", "fire": 0, "intruder": 0, "animal": 2, "bird": 0}


def test_analyse_works_without_any_model_file():
    out = vision.analyse(_picture((0, 120, 255)), None, None, None)
    assert out["fire"] is True and out["animal"] == 0 and out["intruder"] is False
