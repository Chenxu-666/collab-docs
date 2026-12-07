"""OnlyOffice 交互封装：docx→pdf 格式转换 + 回调/转换结果文件下载。"""
import httpx

from ..core.config import INTERNAL_API_URL, ONLYOFFICE_INTERNAL_URL
from ..core.security import sign_oo_token

# 连接失败快速返回（OnlyOffice 未启动时不应长时间阻塞上传），读取留足转换时间
# read 设为 60s：普通 docx→PDF 转换几秒内完成；避免 OnlyOffice 异常时上传接口被阻塞过久
_TIMEOUT = httpx.Timeout(connect=5.0, read=60.0, write=30.0, pool=5.0)


def _abs_url(url: str) -> str:
    """OnlyOffice 返回的 fileUrl 可能是相对路径，补全为内网绝对地址。"""
    if url.startswith("/"):
        return ONLYOFFICE_INTERNAL_URL + url
    return url


def download(url: str) -> bytes:
    """下载 OnlyOffice 生成的临时文件（转换结果 / 回调保存的新文件）。"""
    r = httpx.get(_abs_url(url), timeout=_TIMEOUT)
    r.raise_for_status()
    return r.content


def convert_to_pdf(source_url: str, key: str) -> bytes:
    """调用 OnlyOffice ConvertService 将源文档同步转换为 PDF，返回 PDF 字节。"""
    resp = httpx.post(
        f"{ONLYOFFICE_INTERNAL_URL}/ConvertService.ashx",
        json={
            "async": False,
            "filetype": "docx",
            "key": key,
            "outputtype": "pdf",
            "title": "convert.docx",
            "url": source_url,
        },
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("error"):
        raise RuntimeError(f"OnlyOffice 转换失败: {data.get('error')}")
    file_url = data.get("fileUrl")
    if not file_url:
        raise RuntimeError("OnlyOffice 转换未返回文件地址")
    return download(file_url)


def convert_docx_to_pdf(doc_id: int, version: int) -> bytes:
    """将某版本 docx 通过 OnlyOffice 转为 PDF 并返回字节。

    OnlyOffice 通过内网 content 接口拉取源 docx（带短期 token），无需登录态。
    """
    token = sign_oo_token(doc_id, version, "content")
    source_url = f"{INTERNAL_API_URL}/api/v1/onlyoffice/documents/{doc_id}/content?token={token}"
    return convert_to_pdf(source_url, f"{doc_id}-v{version}")
