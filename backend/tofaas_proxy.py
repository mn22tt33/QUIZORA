# -*- coding: utf-8 -*-
"""بوابة بروكسي داخلي لصفحات امتحان TOFAAS لحقن بطاقة QUIZORA العائمة تلقائياً."""

import gzip
import re
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlsplit

ALLOWED_HOST_SUFFIXES = (
    "programming-testing.com",
    "programming-sc.com",
    "sprix-portal.com",
)

MEDIA_CDN_SUFFIXES = (
    "cloudfront.net",
    "amazonaws.com",
)

DEFAULT_TOFAAS_HOST = "egy.programming-testing.com"


def is_allowed_host(host: str, include_media_cdn: bool = False) -> bool:
    clean = str(host or "").strip().lower().split(":")[0]
    if not clean:
        return False
    suffixes = ALLOWED_HOST_SUFFIXES + (MEDIA_CDN_SUFFIXES if include_media_cdn else ())
    return any(clean == s or clean.endswith("." + s) for s in suffixes)


def infer_tofaas_host(handler):
    """يستنتج host توفاس من Referer أو كوكي qz_tofaas_host لالتقاط مسارات الـ SPA."""
    ref = str(handler.headers.get("Referer") or "")
    m = re.search(r"/tofaas-proxy/([A-Za-z0-9.-]+)", ref)
    if m and is_allowed_host(m.group(1)):
        return m.group(1)
    cookie_hdr = str(handler.headers.get("Cookie") or "")
    cm = re.search(r"(?:^|;\s*)qz_tofaas_host=([A-Za-z0-9.-]+)", cookie_hdr)
    if cm and is_allowed_host(cm.group(1)):
        return cm.group(1)
    return None


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_CTX = ssl.create_default_context()
_OPENER = urllib.request.build_opener(
    _NoRedirectHandler(),
    urllib.request.HTTPSHandler(context=_CTX),
)
_FOLLOW_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_CTX),
)


def _rewrite_absolute_hosts(text: str) -> str:
    def _repl(m):
        host = m.group(2)
        if is_allowed_host(host, include_media_cdn=True):
            return f"/tofaas-proxy/{host}"
        return m.group(0)

    return re.sub(r"(https?:)//([A-Za-z0-9.-]+)", _repl, text, flags=re.IGNORECASE)


def _head_interceptor_script(host: str, clean_url: str) -> str:
    safe_url = clean_url.replace("\\", "\\\\").replace("'", "\\'")
    return (
        "<script>(function(){"
        "var P='/tofaas-proxy/" + host + "';"
        "document.cookie='qz_tofaas_host=" + host + "; path=/';"
        "if(location.pathname.indexOf('/tofaas-proxy/')===0){"
        "try{history.replaceState(history.state,'','" + safe_url + "');}catch(e){}"
        "}"
        "function notifyParent(){try{if(window.parent&&window.parent!==window){window.parent.postMessage({type:'qz_tofaas_nav',url:'https://" + host + "'+location.pathname+location.search,title:document.title||''},'*');}}catch(e){}}"
        "notifyParent();"
        "window.addEventListener('DOMContentLoaded',notifyParent);"
        "window.addEventListener('load',notifyParent);"
        "var _ps=history.pushState;history.pushState=function(){var r=_ps.apply(this,arguments);notifyParent();return r;};"
        "var _rs=history.replaceState;history.replaceState=function(){var r=_rs.apply(this,arguments);notifyParent();return r;};"
        "window.addEventListener('popstate',notifyParent);"
        "var _wo=window.open;window.open=function(u){if(u){location.href=rw(String(u));return window;}return _wo.apply(this,arguments);};"
        "function rw(u){"
        "if(u&&typeof u==='object'&&u.url)u=u.url;"
        "if(typeof u!=='string')return u;"
        "if(u.indexOf('/tofaas-proxy/')===0||u.indexOf('/tofaas-card.js')===0||u.indexOf('/api/tofaas/')===0)return u;"
        "var m=u.match(/^https?:\\/\\/([^\\/]+)(.*)$/i);"
        "if(m){"
        "var h=m[1].toLowerCase();"
        "if(h.endsWith('programming-testing.com')||h.endsWith('programming-sc.com')||h.endsWith('sprix-portal.com')||h.endsWith('cloudfront.net')||h.endsWith('amazonaws.com')){"
        "return '/tofaas-proxy/'+h+(m[2]||'/');"
        "}"
        "}"
        "if(u.indexOf('/')===0&&u.indexOf('//')!==0)return P+u;"
        "return u;"
        "}"
        "if(window.fetch){var _f=window.fetch;window.fetch=function(i,n){"
        "if(typeof i==='string')i=rw(i);"
        "else if(i&&typeof i==='object'&&i.url){try{i=new Request(rw(i.url),i);}catch(e){}}"
        "return _f.call(this,i,n);};}"
        "var _xo=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u){arguments[1]=rw(u);return _xo.apply(this,arguments);};"
        "})();</script>"
    )


def _rewrite_html(html: str, host: str, clean_url: str = "/") -> str:
    html = re.sub(
        r'<meta[^>]+http-equiv\s*=\s*["\']Content-Security-Policy["\'][^>]*>',
        "",
        html,
        flags=re.IGNORECASE,
    )
    html = _rewrite_absolute_hosts(html)

    def _attr_repl(m):
        attr, quote, path = m.group(1), m.group(2), m.group(3)
        if (
            path.startswith("//")
            or path.startswith("/tofaas-proxy/")
            or path.startswith("/tofaas-card.js")
            or path.startswith("/api/tofaas/")
        ):
            return m.group(0)
        return f"{attr}={quote}/tofaas-proxy/{host}{path}{quote}"

    html = re.sub(
        r'\b(href|src|action|data-src)\s*=\s*(["\'])(/[^"\']*)\2',
        _attr_repl,
        html,
        flags=re.IGNORECASE,
    )

    head_js = _head_interceptor_script(host, clean_url)
    if re.search(r"<head[^>]*>", html, flags=re.IGNORECASE):
        html = re.sub(r"(<head[^>]*>)", r"\1" + head_js, html, count=1, flags=re.IGNORECASE)
    else:
        html = head_js + html

    inject_tag = '<script src="/tofaas-card.js"></script>'
    if re.search(r"</body>", html, flags=re.IGNORECASE):
        html = re.sub(r"</body>", f"{inject_tag}</body>", html, count=1, flags=re.IGNORECASE)
    else:
        html += inject_tag
    return html


def _rewrite_cookie_header(cookie_val: str, is_https: bool) -> str:
    parts = [p.strip() for p in cookie_val.split(";")]
    kept = []
    for p in parts:
        pl = p.lower()
        if pl.startswith("domain="):
            continue
        if pl == "secure" and not is_https:
            continue
        if pl.startswith("path="):
            kept.append("Path=/")
            continue
        kept.append(p)
    return "; ".join(kept)


def handle_tofaas_proxy(handler, method: str, override_host: str = None) -> bool:
    """يعالج أي طلب عبر /tofaas-proxy أو مسارات الـ SPA المستنتجة."""
    parsed = urlsplit(handler.path)
    path = parsed.path

    if override_host:
        host = override_host
        sub_path = path or "/"
    else:
        if path in ("/tofaas-proxy", "/tofaas-proxy/"):
            handler.send_response(302)
            handler.send_header("Location", f"/tofaas-proxy/{DEFAULT_TOFAAS_HOST}/")
            handler.send_header("Cache-Control", "no-store")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return True

        if not path.startswith("/tofaas-proxy/"):
            return False

        rest = path[len("/tofaas-proxy/"):]
        if "/" in rest:
            host, sub_path = rest.split("/", 1)
            sub_path = "/" + sub_path
        else:
            host, sub_path = rest, "/"

    if not is_allowed_host(host, include_media_cdn=True):
        handler._json(403, {"ok": False, "error": "هذا النطاق غير مسموح عبر بوابة توفاس."})
        return True

    target_url = f"https://{host}{sub_path}"
    if parsed.query:
        target_url += f"?{parsed.query}"

    body = None
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        try:
            length = int(handler.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length > 0:
            body = handler.rfile.read(min(length, 8 * 1024 * 1024))

    fwd_headers = {
        "Host": host,
        "Accept-Encoding": "gzip",
        "User-Agent": handler.headers.get("User-Agent") or "Mozilla/5.0",
    }
    if not any(host.endswith(s) for s in MEDIA_CDN_SUFFIXES):
        fwd_headers["Origin"] = f"https://{host}"
        fwd_headers["Referer"] = f"https://{host}/"
        for h_name in ("Cookie", "Content-Type", "Accept", "Accept-Language", "Authorization", "X-Requested-With", "X-CSRF-Token"):
            val = handler.headers.get(h_name)
            if val:
                fwd_headers[h_name] = val
    else:
        for h_name in ("Accept", "Range"):
            val = handler.headers.get(h_name)
            if val:
                fwd_headers[h_name] = val

    req = urllib.request.Request(target_url, data=body, headers=fwd_headers, method=method)

    try:
        resp = _OPENER.open(req, timeout=20)
        status = resp.status
        resp_headers = resp.headers
        raw_bytes = resp.read()
    except urllib.error.HTTPError as err:
        status = err.code
        resp_headers = err.headers
        raw_bytes = err.read() if hasattr(err, "read") else b""
        # إذا كان رداً بتحويل 301/302/307/308 نحو CDN للوسائط (S3 / CloudFront)، نجلبه مباشرة لتفادي أخطاء CORS
        loc = resp_headers.get("Location") if resp_headers else None
        if status in (301, 302, 303, 307, 308) and loc:
            sp_loc = urlsplit(loc)
            if sp_loc.netloc and any(sp_loc.netloc.lower().endswith(s) for s in MEDIA_CDN_SUFFIXES):
                try:
                    cdn_req = urllib.request.Request(loc, headers={"User-Agent": fwd_headers["User-Agent"]})
                    cdn_resp = _FOLLOW_OPENER.open(cdn_req, timeout=20)
                    status = cdn_resp.status
                    resp_headers = cdn_resp.headers
                    raw_bytes = cdn_resp.read()
                except Exception:
                    pass
    except Exception as exc:
        handler._json(502, {"ok": False, "error": f"تعذر الاتصال بمنصة توفاس: {exc}"})
        return True

    if str(resp_headers.get("Content-Encoding") or "").lower() == "gzip":
        try:
            raw_bytes = gzip.decompress(raw_bytes)
        except Exception:
            pass

    content_type = str(resp_headers.get("Content-Type") or "application/octet-stream")
    ct_lower = content_type.lower()

    if "text/html" in ct_lower:
        text = raw_bytes.decode("utf-8", errors="replace")
        clean_url = sub_path + (f"?{parsed.query}" if parsed.query else "")
        raw_bytes = _rewrite_html(text, host, clean_url).encode("utf-8")
        content_type = "text/html; charset=utf-8"
    elif "javascript" in ct_lower or "application/json" in ct_lower:
        text = raw_bytes.decode("utf-8", errors="replace")
        raw_bytes = _rewrite_absolute_hosts(text).encode("utf-8")

    is_https = str(handler.headers.get("X-Forwarded-Proto") or "").lower() == "https"

    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Access-Control-Allow-Origin", "*")
    if not any(host.endswith(s) for s in MEDIA_CDN_SUFFIXES):
        handler.send_header("Set-Cookie", f"qz_tofaas_host={host}; Path=/")

    loc = resp_headers.get("Location")
    if loc and status in (301, 302, 303, 307, 308):
        sp = urlsplit(loc)
        if sp.scheme and sp.netloc and is_allowed_host(sp.netloc, include_media_cdn=True):
            new_loc = f"/tofaas-proxy/{sp.netloc}{sp.path or '/'}"
            if sp.query:
                new_loc += f"?{sp.query}"
            handler.send_header("Location", new_loc)
        elif loc.startswith("/") and not loc.startswith("/tofaas-proxy/"):
            handler.send_header("Location", f"/tofaas-proxy/{host}{loc}")
        else:
            handler.send_header("Location", loc)

    if hasattr(resp_headers, "get_all") and not any(host.endswith(s) for s in MEDIA_CDN_SUFFIXES):
        for sc in resp_headers.get_all("Set-Cookie") or []:
            handler.send_header("Set-Cookie", _rewrite_cookie_header(sc, is_https))

    handler.send_header("Content-Length", str(len(raw_bytes)))
    handler.end_headers()
    if method != "HEAD":
        handler.wfile.write(raw_bytes)
    return True
