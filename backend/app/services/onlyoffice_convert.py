"""OnlyOffice 文档转换服务：docx ↔ pdf 互转。

通过 OnlyOffice 文档服务器的 ConvertService.ashx 完成格式转换：
- 源文件经一个 OnlyOffice 容器可达的 URL 下载（复用 /documents/{id}/content 的短期令牌）
- 请求体用 ONLYOFFICE_SECRET 签名（JWT），与编辑器回调共用同一套密钥
- 转换结果从返回的 fileUrl 下载，仅允许下载 OnlyOffice 域名，防止 SSRF
"""
import json
import uuid
import urllib.request
from urllib.parse import urlsplit

from ..core.config import APP_BASE_URL, ONLYOFFICE_URL
from ..core.security import sign_content_token, sign_onlyoffice_payload

_MAX_RESULT = 100 * 1024 * 1024  # 100MB


def content_url(doc_id: int, version: int, fmt: str) -> str:
    """构造 OnlyOffice 可下载的源文件 URL（带短期内容令牌与明确格式）。"""
    token = sign_content_token(doc_id, version, "admin", fmt)
    return f"{APP_BASE_URL}/api/v1/documents/{doc_id}/content?token={token}&version={version}"


def _allowed_result_host(url: str) -> bool:
    """转换结果只允许来自 OnlyOffice 服务器本身，防止 SSRF。"""
    try:
        host = urlsplit(url).netloc.lower()
    except Exception:
        return False
    if not ONLYOFFICE_URL or not host:
        return False
    try:
        allowed = urlsplit(ONLYOFFICE_URL).netloc.lower()
    except Exception:
        return False
    return host == allowed


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _download(url: str) -> bytes:
    if not _allowed_result_host(url):
        raise RuntimeError("转换结果地址不合法")
    opener = urllib.request.build_opener(_NoRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "collab-docs"})
    with opener.open(req, timeout=120) as resp:
        data = resp.read(_MAX_RESULT + 1)
    if len(data) > _MAX_RESULT:
        raise RuntimeError("转换结果过大")
    return data


def convert_file(src_url: str, src_ext: str, dst_ext: str, title: str) -> bytes:
    """把 src_url 指向的 src_ext 文件转换为 dst_ext，返回结果字节。

    src_ext / dst_ext 取 "docx" 或 "pdf"。依赖 ONLYOFFICE_URL 已配置，否则抛 RuntimeError。
    """
    if not ONLYOFFICE_URL:
        raise RuntimeError("未配置 OnlyOffice 服务，无法在线转换")
    payload = {
        "async": False,
        "filetype": src_ext,
        "key": uuid.uuid4().hex[:12],
        "outputtype": dst_ext,
        "title": title,
        "url": src_url,
    }
    token = sign_onlyoffice_payload(payload)
    body = {**payload, "token": token}
    req = urllib.request.Request(
        f"{ONLYOFFICE_URL}/ConvertService.ashx",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    if result.get("error"):
        raise RuntimeError(f"转换失败: {result.get('error')}")
    file_url = result.get("fileUrl") or ""
    if not file_url:
        raise RuntimeError("转换结果缺失")
    return _download(file_url)
