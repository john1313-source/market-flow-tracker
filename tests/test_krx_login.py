import json

import pytest
import requests

from market_tracker import krx_login


class FakeKrx(requests.adapters.BaseAdapter):
    """로그인 요청에 준비한 응답을 차례로 돌려주는 가짜 KRX 서버입니다."""

    def __init__(self, answers):
        super().__init__()
        self.answers = list(answers)
        self.logins = 0

    def send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.url = request.url
        response.request = request
        response._content = b""
        if request.method == "POST":
            self.logins += 1
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            response._content = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        return response

    def close(self):
        pass


@pytest.fixture
def krx(monkeypatch):
    def install(*answers):
        fake = FakeKrx(answers)
        monkeypatch.setattr(requests.Session, "get_adapter", lambda self, url: fake)
        return fake

    return install


def body(code, message=""):
    return {"_error_code": code, "_error_message": message}


def test_success_registers_session(krx):
    fake = krx(body("CD001"))
    krx_login.login_krx_once("id", "pw", sleep=lambda _: None)
    from pykrx.website.comm.auth import get_auth_session

    assert get_auth_session().is_valid()
    assert fake.logins == 1


def test_rejection_stops_after_one_login_and_shows_reason(krx):
    fake = krx(body("CD999", "아이디 또는 비밀번호 오류"), body("CD999"))
    with pytest.raises(krx_login.KrxLoginRejected, match="CD999.*아이디 또는 비밀번호 오류"):
        krx_login.login_krx_once("id", "pw", sleep=lambda _: None)
    assert fake.logins == 1


def test_password_change_request_is_explained(krx):
    krx(body("CD010", "패스워드 변경 필요"))
    with pytest.raises(krx_login.KrxLoginRejected, match="비밀번호 변경을 요구"):
        krx_login.login_krx_once("id", "pw", sleep=lambda _: None)


def test_duplicate_login_is_taken_over(krx):
    fake = krx(body("CD011"), body("CD001"))
    krx_login.login_krx_once("id", "pw", sleep=lambda _: None)
    assert fake.logins == 2


def test_timeout_and_broken_answer_are_retried(krx):
    fake = krx(requests.ReadTimeout("slow"), b"<html>", body("CD001"))
    waits = []
    krx_login.login_krx_once("id", "pw", sleep=waits.append)
    assert fake.logins == 3
    assert waits == [30, 30]


def test_timeout_gives_up_after_three(krx):
    fake = krx(*[requests.ReadTimeout("slow")] * 3)
    with pytest.raises(requests.ReadTimeout):
        krx_login.login_krx_once("id", "pw", sleep=lambda _: None)
    assert fake.logins == 3
