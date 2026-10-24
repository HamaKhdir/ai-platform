from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware


async def _call(trusted, peer, xff):
    seen = {}

    async def app(scope, receive, send):
        seen["client"] = scope["client"]

    mw = ProxyHeadersMiddleware(app, trusted_hosts=trusted)
    scope = {"type": "http", "client": (peer, 1234),
             "headers": [(b"x-forwarded-for", xff.encode())]}
    await mw(scope, None, None)
    return seen["client"][0]


async def test_trusted_proxy_exposes_real_client():
    assert await _call("172.18.0.0/16", "172.18.0.5", "203.0.113.9") == "203.0.113.9"


async def test_untrusted_peer_cannot_spoof_ip():
    assert await _call("172.18.0.0/16", "198.51.100.7", "1.2.3.4") == "198.51.100.7"


async def test_spoofed_prefix_is_ignored_when_proxy_appends():
    got = await _call("172.18.0.0/16", "172.18.0.5", "1.2.3.4, 203.0.113.9")
    assert got == "203.0.113.9"


async def test_default_trusts_only_localhost():
    assert await _call("127.0.0.1", "10.0.0.5", "1.2.3.4") == "10.0.0.5"


async def test_wildcard_trusts_everyone_so_it_must_never_be_used():
    assert await _call("*", "198.51.100.7", "1.2.3.4") == "1.2.3.4"
