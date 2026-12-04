"""Shopper flow: camera-to-camera movement counts from Re-ID-linked visits."""
from datetime import datetime, timedelta

from app.routers.reid import summarize_flows

T0 = datetime(2026, 12, 4, 10, 0, 0)


def v(gid, cam, minute):
    return {"global_id": gid, "camera_id": cam, "first_seen": T0 + timedelta(minutes=minute)}


def test_counts_each_camera_change_in_time_order():
    out = summarize_flows([v("A", 2, 5), v("A", 1, 0), v("A", 3, 9), v("B", 1, 1), v("B", 2, 4)])
    assert out["flows"] == [{"from": 1, "to": 2, "count": 2}, {"from": 2, "to": 3, "count": 1}]
    assert out["identities"] == 2 and out["moved"] == 2


def test_staying_on_one_camera_is_not_a_flow():
    out = summarize_flows([v("A", 1, 0), v("A", 1, 3), v("B", 2, 1)])
    assert out["flows"] == [] and out["moved"] == 0 and out["identities"] == 2


def test_visits_without_identity_are_ignored():
    out = summarize_flows([{"global_id": None, "camera_id": 1, "first_seen": T0}, v("A", 1, 0), v("A", 2, 1)])
    assert out["flows"] == [{"from": 1, "to": 2, "count": 1}]
