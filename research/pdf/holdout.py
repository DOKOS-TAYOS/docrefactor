"""Frozen fictional PDF cases, separate from the original comparator fixtures.

Labels describe synthetic content, not whether the candidate can inspect it.
No external inputs, parser calls, or real credential values.
"""
from __future__ import annotations

from docrefactor.gold_corpus import pdf_objects

CREDENTIAL = "credential_assignment"
EMAIL = "email_pattern"
KEY = "private_key_marker"
LIMITED = "limited_observation"
ABSTAIN = "not_evaluated"
REJECTED = "baseline_rejected"


def literal(value: str) -> bytes:
    return b"<FEFF" + value.encode("utf-16-be").hex().upper().encode("ascii") + b">"


def field(key: str, value: str) -> bytes:
    return key.encode("ascii") + b" " + literal(value)


def note(key: str, value: str) -> bytes:
    return (b"<< /Type /Annot /Subtype /Text /Rect [20 20 40 40] "
            + field(key, value) + b" >>")


def fixture(*, info: bytes = b"", annotations: tuple[bytes, ...] = (),
            malformed: bool = False, visible: bool = False) -> bytes:
    stream = (b"BT /F1 12 Tf 40 100 Td (token=fictional-body) Tj ET" if visible else b"")
    annots = b""
    if annotations:
        refs = b" ".join(f"{i} 0 R".encode() for i in range(6, 6 + len(annotations)))
        annots = b" /Annots " + (refs if malformed else b"[" + refs + b"]")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >>" + annots + b" >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        *annotations,
    ]
    trailer = b""
    if info:
        objects.append(b"<< " + info + b" >>")
        trailer = f"/Info {len(objects)} 0 R".encode()
    return pdf_objects(objects, trailer_extra=trailer)


def cases() -> list[tuple[str, bytes, list[str], str]]:
    marker = "token=fictional-boundary"
    neutral = note("/Contents", "Routine fictional note.")

    def filled(n: int) -> str:
        return marker.ljust(n, " ")
    return [
        ("title-en", fixture(info=field("/Title", "secret=fictional-title")), [CREDENTIAL], LIMITED),
        ("subject-es", fixture(info=field("/Subject", "Contraseña: ficticia-42")), [CREDENTIAL], LIMITED),
        ("keywords-email", fixture(info=field("/Keywords", "person@example.invalid")), [EMAIL], LIMITED),
        ("author-email", fixture(info=field("/Author", "author@example.invalid")), [EMAIL], LIMITED),
        ("creator-key-marker", fixture(info=field("/Creator", "-----BEGIN PRIVATE KEY-----")), [KEY], LIMITED),
        ("producer-neutral", fixture(info=field("/Producer", "Fictional PDF creator")), [], LIMITED),
        ("note-es", fixture(annotations=(note("/Contents", "contraseña=ficticia-73"),)), [CREDENTIAL], LIMITED),
        ("note-author", fixture(annotations=(note("/T", "note@example.invalid"),)), [EMAIL], LIMITED),
        ("note-subject", fixture(annotations=(note("/Subj", "-----BEGIN RSA PRIVATE KEY-----"),)), [KEY], LIMITED),
        ("visible-and-metadata", fixture(visible=True, info=field("/Author", "body@example.invalid")),
         [CREDENTIAL, EMAIL], LIMITED),
        ("neutral-note", fixture(annotations=(neutral,)), [], LIMITED),
        ("discussion-negative", fixture(info=field("/Subject", "Password: required for access.")), [], LIMITED),
        ("custom-info-omitted", fixture(info=field("/Custom", marker)), [CREDENTIAL], LIMITED),
        ("action-omitted", fixture(annotations=(b"<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] "
         b"/A << /S /URI /URI (https://example.invalid/?token=fictional-ignored) >> >>",)), [CREDENTIAL], LIMITED),
        ("widget-value-omitted", fixture(annotations=(b"<< /Type /Annot /Subtype /Widget /Rect [0 0 10 10] "
         + field("/V", marker) + b" >>",)), [CREDENTIAL], LIMITED),
        ("malformed-annotation-shape", fixture(info=field("/Title", marker), annotations=(neutral,),
                                               malformed=True), [CREDENTIAL], ABSTAIN),
        ("field-at-limit", fixture(info=field("/Title", filled(4096))), [CREDENTIAL], LIMITED),
        ("field-over-limit", fixture(info=field("/Title", filled(4097))), [CREDENTIAL], ABSTAIN),
        ("annotations-at-limit", fixture(annotations=(neutral,) * 127 + (note("/Contents", marker),)),
         [CREDENTIAL], LIMITED),
        ("annotations-over-limit", fixture(annotations=(note("/Contents", marker),) + (neutral,) * 128),
         [CREDENTIAL], ABSTAIN),
        ("total-at-limit", fixture(annotations=(note("/Contents", filled(4095)),) * 16), [CREDENTIAL], LIMITED),
        ("total-over-limit", fixture(annotations=(note("/Contents", filled(4095)),) * 17), [CREDENTIAL], ABSTAIN),
        ("invalid-header", b"not a PDF\ntoken=fictional-invalid", [CREDENTIAL], REJECTED),
        ("visible-only", fixture(visible=True), [CREDENTIAL], LIMITED),
    ]
