"""Local date and time in /api/latest (dd/mm/yy, hh:mm, Europe/Paris)."""
import re


def test_summer_time(app_module):
    assert app_module.local_date_time("2026-07-14T20:05:00+00:00") == ("14/07/26", "22:05")


def test_winter_time(app_module):
    assert app_module.local_date_time("2026-12-02T19:50:00+00:00") == ("02/12/26", "20:50")


def test_crosses_midnight(app_module):
    assert app_module.local_date_time("2026-12-02T23:30:00+00:00") == ("03/12/26", "00:30")


def test_api_fields_format(user_client):
    user_client.send("hello")
    msg = user_client.get("/api/latest").get_json()[0]
    assert re.fullmatch(r"\d\d/\d\d/\d\d", msg["date"])
    assert re.fullmatch(r"\d\d:\d\d", msg["time"])
