#!/usr/bin/env python3
"""Writes mkos-open.desktop and MKOS's default-app list from one table.   python3 tools/make-mimeapps.py"""
from pathlib import Path

TYPES = {
    "archives": "application/zip application/x-zip-compressed application/x-7z-compressed application/vnd.rar application/x-rar application/x-rar-compressed application/x-tar application/x-compressed-tar "
                "application/x-bzip-compressed-tar application/x-bzip2-compressed-tar application/x-xz-compressed-tar application/x-zstd-compressed-tar application/x-lzma-compressed-tar application/x-lz4-compressed-tar application/gzip application/x-gzip "
                "application/x-bzip application/x-bzip2 application/bzip2 application/x-xz application/zstd application/x-lzma application/x-lz4 application/vnd.ms-cab-compressed application/x-cpio "
                "application/vnd.debian.binary-package application/x-deb application/x-rpm application/vnd.comicbook+zip application/vnd.comicbook-rar",
    "pictures": "image/png image/apng image/jpeg image/webp image/gif image/bmp image/svg+xml image/svg+xml-compressed image/avif image/heif image/heic image/jxl image/tiff image/vnd.microsoft.icon image/x-tga image/qoi "
                "image/x-portable-anymap image/x-portable-pixmap image/x-portable-graymap image/x-portable-bitmap image/x-exr",
    "documents": "application/pdf application/vnd.openxmlformats-officedocument.wordprocessingml.document application/vnd.openxmlformats-officedocument.wordprocessingml.template application/vnd.ms-word.document.macroEnabled.12 "
                 "application/vnd.oasis.opendocument.text application/vnd.oasis.opendocument.text-template",
    "sheets": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet application/vnd.openxmlformats-officedocument.spreadsheetml.template application/vnd.ms-excel.sheet.macroEnabled.12 application/vnd.oasis.opendocument.spreadsheet "
              "text/csv text/tab-separated-values",
    "slides": "application/vnd.openxmlformats-officedocument.presentationml.presentation application/vnd.openxmlformats-officedocument.presentationml.slideshow application/vnd.oasis.opendocument.presentation",
    "text": "text/plain text/markdown text/x-log application/json application/toml application/yaml application/x-yaml application/xml text/x-readme application/x-subrip text/vtt",
}
MEDIA = ("video/mp4 video/x-matroska video/webm video/quicktime video/x-msvideo video/vnd.avi video/mpeg video/ogg video/3gpp video/x-flv video/x-ms-wmv "
         "audio/mpeg audio/mp4 audio/aac audio/flac audio/x-flac audio/ogg audio/x-vorbis+ogg audio/x-opus+ogg audio/x-wav audio/vnd.wave audio/x-ms-wma audio/x-aiff")
OUT = Path(__file__).resolve().parent.parent / "iso/airootfs/usr/share/applications"

ours = " ".join(TYPES.values()).split()
(OUT / "mkos-open.desktop").write_text(f"""[Desktop Entry]
Type=Application
Name=MKOS Opener
GenericName=File Opener
Comment=Open zip files, pictures, PDF, Excel, Word, slides, text, music and video
Icon=mkos-open
Exec=mkos-open %F
Terminal=false
Categories=Utility;Archiving;Viewer;
Keywords=zip;unzip;extract;rar;7z;image;photo;picture;viewer;pdf;excel;xlsx;csv;sheet;word;docx;document;slides;text;editor;notes;video;music;
MimeType={";".join(ours + MEDIA.split())};
StartupNotify=true
StartupWMClass=org.mkos.Open
""")
(OUT / "mimeapps.list").write_text("# What MKOS opens files with. Your own choice (right click › Open with) always wins over this list.\n# Written by tools/make-mimeapps.py\n[Default Applications]\n"
                                   + "".join(f"{t}=mkos-open.desktop\n" for t in ours + MEDIA.split()))
print(len(ours), "types +", len(MEDIA.split()), "media")
