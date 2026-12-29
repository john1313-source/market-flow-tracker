from __future__ import annotations

import contextlib
import io
import os
import time

import requests

NETWORK_ATTEMPTS = 3
NETWORK_WAIT_SECONDS = 30

REASONS = {
    "CD010": "KRX가 비밀번호 변경을 요구합니다. KRX 사이트에서 바꾼 뒤 GitHub의 KRX_PW도 새 값으로 바꾸세요.",
    "CD011": "같은 계정이 다른 곳에서 로그인 중이라 거절됐습니다.",
}
DEFAULT_REASON = "KRX 사이트에서 직접 로그인되는지 확인하고, 비밀번호를 바꿨다면 GitHub의 KRX_PW도 새 값으로 바꾸세요."


class KrxLoginRejected(RuntimeError):
    """KRX가 로그인을 거절했을 때 발생합니다. 다시 시도하지 않습니다."""


def _import_auth():
    # pykrx는 import만 해도 로그인을 시도합니다. 그때는 계정을 잠시 가려 중복 로그인을 막습니다.
    saved = {key: os.environ.pop(key, None) for key in ("KRX_ID", "KRX_PW")}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            from pykrx.website.comm import auth
    finally:
        os.environ.update({key: value for key, value in saved.items() if value is not None})
    return auth


def login_krx_once(login_id: str, login_pw: str, sleep=time.sleep) -> None:
    """KRX에 로그인해 pykrx 세션으로 등록합니다.

    접속 지연처럼 잠깐의 장애만 다시 시도하고, 거절되면 KRX가 준 코드와 문구를 남기고 바로 멈춥니다.
    """
    auth = _import_auth()
    for attempt in range(1, NETWORK_ATTEMPTS + 1):
        answer: dict[str, str] = {}

        def remember(response, *args, **kwargs):
            if response.url.startswith(auth.LOGIN_URL):
                body = response.json()
                answer["code"] = str(body.get("_error_code", ""))
                answer["message"] = str(body.get("_error_message", ""))

        session = requests.Session()
        session.hooks["response"].append(remember)
        try:
            accepted = auth.login_krx(login_id, login_pw, session)
        except (requests.RequestException, ValueError) as exc:
            if attempt == NETWORK_ATTEMPTS:
                raise
            print(f"KRX 접속 장애 ({type(exc).__name__}) - {NETWORK_WAIT_SECONDS}초 뒤 다시 시도 {attempt}/{NETWORK_ATTEMPTS - 1}")
            sleep(NETWORK_WAIT_SECONDS)
            continue

        if not accepted:
            code = answer.get("code") or "코드 없음"
            message = answer.get("message") or "문구 없음"
            raise KrxLoginRejected(
                f"KRX 로그인 거절 [{code}] {message} - {REASONS.get(code, DEFAULT_REASON)}"
            )

        krx_session = auth.KRXSession(session=session, is_authenticated=True)
        for cookie in session.cookies:
            krx_session.cookies[cookie.name] = {
                "value": cookie.value,
                "domain": cookie.domain,
                "path": cookie.path,
                "secure": cookie.secure,
                "expires": cookie.expires or 0,
            }
        auth.set_auth_session(krx_session)
        print("KRX 로그인 완료.")
        return
