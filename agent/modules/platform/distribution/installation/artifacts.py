"""Package-relative ZIP adapter for Resolution and managed.Source."""
from io import BytesIO
from pathlib import PurePosixPath
import stat
import unicodedata
from zipfile import BadZipFile, ZipFile, ZipInfo

from modules.core.development import packaging
from modules.core.foundation.common.filesystem.transaction import File
from ..resolution import v2


def encode(files):
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        for name, (raw, executable) in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            archive.writestr(info, raw)
    return buf.getvalue()


def decode(raw):
    files = {}
    seen = set()
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > 10000 or sum(i.file_size for i in entries) > 256 << 20:
                raise ValueError("制品过大")
            for info in entries:
                name = info.orig_filename
                path = PurePosixPath(name)
                key = unicodedata.normalize("NFC", name).casefold()
                mode = info.external_attr >> 16
                if (name != info.filename or not path.parts or path.is_absolute()
                        or str(path) != name or ".." in path.parts or key in seen
                        or "\\" in name or ":" in name or info.flag_bits & 1
                        or stat.S_IFMT(mode) not in (0, stat.S_IFREG)
                        or set(path.parts) & {"dev", "tests", "evals", "__pycache__", ".env", ".git"}):
                    raise ValueError(f"非法制品条目: {name}")
                seen.add(key)
                files[name] = File(archive.read(info), 0o755 if mode & 0o111 else 0o644)
    except BadZipFile as exc:
        raise ValueError("无效 ZIP") from exc
    if "manifest.yaml" not in files:
        raise ValueError("缺少清单")
    data = packaging.parse_manifest(files["manifest.yaml"].data)
    kind, _ = packaging.validate_v2(data)
    includes = data["distribution"]["include"]
    for name in files:
        if name != "manifest.yaml" and not any(PurePosixPath(name).is_relative_to(p) for p in includes):
            raise ValueError(f"未发布资源: {name}")
        if any(str(parent).casefold() in seen for parent in PurePosixPath(name).parents):
            raise ValueError("文件与目录冲突")
    for p in [*includes, *data["exports"].values()]:
        if not any(PurePosixPath(name).is_relative_to(p) for name in files):
            raise ValueError(f"缺少资源: {p}")
    if (kind == "skill") != ("SKILL.md" in files):
        raise ValueError("技能文档与包类型不一致")
    return files


def candidate(raw, *, source, snapshot, platform):
    files = decode(raw)
    return v2.Candidate(source, snapshot, platform, files["manifest.yaml"].data, raw,
                        files["SKILL.md"].data if "SKILL.md" in files else None)


def unpack(item):
    files = decode(item.artifact)
    if (item.manifest != files["manifest.yaml"].data
            or item.skill_md != (files["SKILL.md"].data if "SKILL.md" in files else None)):
        raise ValueError("清单或技能文档不属于该制品")
    return files
