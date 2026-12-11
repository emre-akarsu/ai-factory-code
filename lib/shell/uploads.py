"""Check an uploaded file before anything reads it. Opens zip files safely."""
import io
import pathlib
import re
import zipfile

from . import Refused

BAD_XML = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.I)


def clean_name(name):
    name = pathlib.PurePosixPath(str(name or "").replace("\\", "/")).name
    name = re.sub(r"[^\w .()+-]", "_", name, flags=re.UNICODE).strip(" .")
    return name[:120] or "file"


def sniff(data):
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if head.startswith(b"<"):
        return "xml"
    if b"\x00" in data[:4096]:
        return None
    try:
        first = data[:4096].decode("utf-8-sig").splitlines()[0]
    except (UnicodeDecodeError, IndexError):
        return None
    return "csv" if "," in first else None


def check(name, data, cfg):
    """Return the file's type, or raise Refused with the reason."""
    limit = cfg.get("max_file_kb", 2048) * 1024
    if not data:
        raise Refused(400, "empty_file", "The file is empty.")
    kind = sniff(data)
    if kind != "zip" and len(data) > limit:
        raise Refused(413, "file_too_large", f"The file is larger than {limit // 1024} KB.")
    ext = pathlib.PurePosixPath(name).suffix.lower().lstrip(".").replace("jpeg", "jpg")
    if kind is None or kind not in cfg.get("types", []) or ext != kind:
        raise Refused(415, "type_not_allowed", "Only " + ", ".join(cfg.get("types", [])) + " files are accepted, and the content must match the file name.")
    if kind == "xml" and BAD_XML.search(data):
        raise Refused(400, "xml_not_safe", "XML files with a DOCTYPE or ENTITY declaration are not accepted.")
    return kind


def expand(name, data, cfg):
    """Yield (name, bytes or Refused) for one upload. A zip gives one item per file inside."""
    kind = check(name, data, cfg)
    if kind != "zip":
        yield clean_name(name), data
        return
    if len(data) > cfg.get("max_zip_mb", 30) * 1024 * 1024:
        raise Refused(413, "file_too_large", "The zip file is too large.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = [i for i in archive.infolist() if not i.is_dir() and "__MACOSX" not in i.filename
                 and not pathlib.PurePosixPath(i.filename).name.startswith(".")]
    except zipfile.BadZipFile:
        raise Refused(400, "bad_zip", "The zip file cannot be read.")
    if len(infos) > cfg.get("max_zip_entries", 3000):
        raise Refused(413, "too_many_files", f"The zip holds more than {cfg.get('max_zip_entries', 3000)} files.")
    if sum(i.file_size for i in infos) > cfg.get("max_zip_mb", 30) * 1024 * 1024 * 4:
        raise Refused(413, "file_too_large", "The zip unpacks to more than is allowed.")
    limit = cfg.get("max_file_kb", 2048) * 1024
    for info in infos:
        inner = clean_name(info.filename)
        if info.flag_bits & 0x1:
            yield inner, Refused(400, "encrypted", "The file is password protected.")
            continue
        if info.file_size > limit:
            yield inner, Refused(413, "file_too_large", f"The file is larger than {limit // 1024} KB.")
            continue
        with archive.open(info) as handle:
            body = handle.read(limit + 1)
        try:
            if check(inner, body, {**cfg, "types": [t for t in cfg.get("types", []) if t != "zip"]}) and len(body) <= limit:
                yield inner, body
            else:
                yield inner, Refused(413, "file_too_large", "The file is too large.")
        except Refused as why:
            yield inner, why
