from datetime import datetime, timezone
from io import BytesIO
import asyncio
from pathlib import Path
import secrets
import zipfile

from docx import Document
from fastapi import FastAPI, UploadFile
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from pydantic import SecretStr
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from unittest.mock import MagicMock
from starlette.formparsers import MultiPartParser

from smarthire_backend.core import security
from smarthire_backend.core.config import Settings
from smarthire_backend.core.security import create_access_token
from smarthire_backend.db.session import get_db
from smarthire_backend.main import create_app
from smarthire_backend.models.entities import Resume, User
from smarthire_backend.services import resume_upload as resume_service

_TEST_SECRET = secrets.token_urlsafe(48)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        jwt_secret_key=SecretStr(_TEST_SECRET),
    )


def _pdf_bytes(text: str = "Resume text for testing") -> bytes:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 20 100 Td ({escaped}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)


def _encrypted_pdf_bytes() -> bytes:
    reader = PdfReader(BytesIO(_pdf_bytes()))
    writer = PdfWriter()
    writer.append(reader)
    writer.encrypt("test-document-password")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _docx_bytes(text: str = "DOCX resume text for testing") -> bytes:
    document = Document()
    if text:
        document.add_paragraph(text)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _token(settings: Settings) -> str:
    return create_access_token("73", settings=settings)


@pytest.fixture
def session_mock() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def test_client(
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[TestClient, User, Path]:
    settings = _settings()
    user = User(id=73, email="person@example.com", password_hash="test-only-hash")
    session_mock.get.return_value = user

    def assign_refresh_values(resume: Resume) -> None:
        resume.id = 9001
        resume.created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)

    session_mock.refresh.side_effect = assign_refresh_values
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    backend_root = tmp_path / "backend"
    storage_dir = backend_root / "private_storage" / "resumes"
    monkeypatch.setattr(resume_service, "BACKEND_ROOT", backend_root)
    monkeypatch.setattr(resume_service, "RESUME_STORAGE_DIR", storage_dir)
    application: FastAPI = create_app(settings)
    application.dependency_overrides[get_db] = lambda: session_mock
    client = TestClient(application, raise_server_exceptions=False)
    yield client, user, storage_dir
    application.dependency_overrides.clear()


def _stored_files(storage_dir: Path) -> list[Path]:
    return list(storage_dir.iterdir()) if storage_dir.exists() else []


def _upload(
    client: TestClient,
    settings: Settings,
    filename: str,
    content: bytes,
    media_type: str,
) -> tuple:
    return client.post(
        "/api/resumes/upload",
        headers={"Authorization": f"Bearer {_token(settings)}"},
        files={"file": (filename, content, media_type)},
    )


def test_valid_pdf_is_extracted_stored_privately_and_assigned_to_user(
    test_client: tuple[TestClient, User, Path], session_mock: MagicMock
) -> None:
    client, user, storage_dir = test_client
    settings = _settings()
    response = _upload(client, settings, "resume.pdf", _pdf_bytes(), "application/pdf")

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": 9001,
        "filename": "resume.pdf",
        "media_type": "application/pdf",
        "file_size_bytes": len(_pdf_bytes()),
        "created_at": "2026-01-01T00:00:00Z",
        "processing_status": "completed",
    }
    assert "storage_key" not in body and "extracted_text" not in body
    resume = session_mock.add.call_args.args[0]
    assert isinstance(resume, Resume)
    assert resume.user_id == user.id
    assert "Resume text for testing" in resume.extracted_text
    assert resume.storage_key not in response.text
    stored_files = _stored_files(storage_dir)
    assert len(stored_files) == 1
    assert stored_files[0].name == resume.storage_key
    assert stored_files[0].suffix == ".pdf"


def test_valid_docx_is_extracted(test_client: tuple[TestClient, User, Path], session_mock: MagicMock) -> None:
    client, _, _ = test_client
    response = _upload(
        client,
        _settings(),
        "resume.docx",
        _docx_bytes(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert response.status_code == 201
    assert "extracted_text" not in response.text
    resume = session_mock.add.call_args.args[0]
    assert resume.media_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert "DOCX resume text for testing" in resume.extracted_text


def test_path_components_in_original_filename_are_not_used_as_storage_path(
    test_client: tuple[TestClient, User, Path]
) -> None:
    client, _, storage_dir = test_client
    response = _upload(client, _settings(), "..\\..\\private\\cv.pdf", _pdf_bytes(), "application/pdf")

    assert response.status_code == 201
    assert response.json()["filename"] == "cv.pdf"
    assert len(list(storage_dir.iterdir())) == 1
    assert next(storage_dir.iterdir()).name != "cv.pdf"


@pytest.mark.parametrize(
    ("filename", "content", "media_type"),
    [
        ("resume.txt", b"not a document", "text/plain"),
        ("resume.pdf", _docx_bytes(), "application/pdf"),
        ("resume.docx", b"PK\x03\x04not a docx archive", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ],
    ids=["unsupported-extension", "signature-mismatch", "malformed-docx"],
)
def test_invalid_types_and_malformed_documents_are_rejected(
    test_client: tuple[TestClient, User, Path],
    filename: str,
    content: bytes,
    media_type: str,
) -> None:
    client, _, storage_dir = test_client
    response = _upload(client, _settings(), filename, content, media_type)

    assert response.status_code == 422
    assert _stored_files(storage_dir) == []


def test_upload_over_ten_megabytes_is_rejected(
    test_client: tuple[TestClient, User, Path]
) -> None:
    client, _, storage_dir = test_client
    content = b"%PDF-1.4\n" + b"x" * resume_service.MAX_RESUME_SIZE_BYTES
    response = _upload(client, _settings(), "large.pdf", content, "application/pdf")

    assert response.status_code == 413
    assert response.json() == {"detail": "The resume exceeds the 10 MB upload limit."}
    assert _stored_files(storage_dir) == []


@pytest.mark.parametrize(
    "content",
    [b"", b"%PDF-1.4 not a valid PDF"],
    ids=["empty-file", "malformed-pdf"],
)
def test_empty_and_malformed_pdf_files_are_rejected(
    test_client: tuple[TestClient, User, Path], content: bytes
) -> None:
    client, _, storage_dir = test_client
    response = _upload(client, _settings(), "resume.pdf", content, "application/pdf")

    assert response.status_code == 422
    assert _stored_files(storage_dir) == []


def test_encrypted_pdf_is_rejected(test_client: tuple[TestClient, User, Path]) -> None:
    client, _, storage_dir = test_client
    response = _upload(client, _settings(), "locked.pdf", _encrypted_pdf_bytes(), "application/pdf")

    assert response.status_code == 422
    assert response.json() == {"detail": "Password-protected PDFs are not supported."}
    assert _stored_files(storage_dir) == []


def test_empty_extracted_text_is_rejected(test_client: tuple[TestClient, User, Path]) -> None:
    client, _, storage_dir = test_client
    response = _upload(client, _settings(), "blank.pdf", _pdf_bytes(""), "application/pdf")

    assert response.status_code == 422
    assert response.json() == {"detail": "The document contains no extractable text."}
    assert _stored_files(storage_dir) == []


def test_docx_zip_bomb_metadata_is_rejected(test_client: tuple[TestClient, User, Path]) -> None:
    client, _, storage_dir = test_client
    archive_buffer = BytesIO()
    with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "x" * (21 * 1024 * 1024))
    response = _upload(
        client,
        _settings(),
        "bomb.docx",
        archive_buffer.getvalue(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert response.status_code == 422
    assert _stored_files(storage_dir) == []


def test_unauthenticated_upload_is_rejected(test_client: tuple[TestClient, User, Path]) -> None:
    client, _, storage_dir = test_client
    response = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.pdf", _pdf_bytes(), "application/pdf")},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert _stored_files(storage_dir) == []


def test_database_failure_rolls_back_and_removes_stored_file(
    test_client: tuple[TestClient, User, Path], session_mock: MagicMock
) -> None:
    client, _, storage_dir = test_client
    session_mock.flush.side_effect = OperationalError(
        "INSERT resumes", {}, Exception("database diagnostic")
    )

    response = _upload(client, _settings(), "resume.pdf", _pdf_bytes(), "application/pdf")

    assert response.status_code == 500
    assert response.json() == {"detail": "Resume upload could not be completed."}
    assert "database diagnostic" not in response.text
    session_mock.rollback.assert_called_once()
    assert _stored_files(storage_dir) == []


def _asgi_oversized_request(client: TestClient, content_length: bytes | None) -> list[dict]:
    body = b"x" * (resume_service.MAX_RESUME_REQUEST_BODY_BYTES + 1)
    headers = [(b"content-type", b"multipart/form-data; boundary=test-boundary")]
    if content_length is not None:
        headers.append((b"content-length", content_length))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/resumes/upload",
        "raw_path": b"/api/resumes/upload",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }
    messages: list[dict] = []
    offset = 0

    async def receive() -> dict:
        nonlocal offset
        if offset >= len(body):
            return {"type": "http.request", "body": b"", "more_body": False}
        end = min(offset + resume_service.CHUNK_SIZE_BYTES, len(body))
        chunk = body[offset:end]
        offset = end
        return {"type": "http.request", "body": chunk, "more_body": offset < len(body)}

    async def send(message: dict) -> None:
        messages.append(message)

    asyncio.run(client.app(scope, receive, send))
    return messages


@pytest.mark.parametrize("content_length", [None, b"1"], ids=["missing", "incorrectly-small"])
def test_total_request_limit_rejects_before_multipart_parser(
    test_client: tuple[TestClient, User, Path],
    monkeypatch: pytest.MonkeyPatch,
    content_length: bytes | None,
) -> None:
    client, _, _ = test_client

    def parser_must_not_run(*args: object, **kwargs: object) -> None:
        pytest.fail("Multipart parser ran before the total request limit.")

    monkeypatch.setattr(MultiPartParser, "parse", parser_must_not_run)
    messages = _asgi_oversized_request(client, content_length)

    response_start = next(message for message in messages if message["type"] == "http.response.start")
    assert response_start["status"] == 413


def test_multiple_file_parts_are_rejected(test_client: tuple[TestClient, User, Path]) -> None:
    client, _, storage_dir = test_client
    response = client.post(
        "/api/resumes/upload",
        headers={"Authorization": f"Bearer {_token(_settings())}"},
        files=[
            ("file", ("first.pdf", _pdf_bytes(), "application/pdf")),
            ("file", ("second.pdf", _pdf_bytes(), "application/pdf")),
        ],
    )
    assert response.status_code in {400, 422}
    assert _stored_files(storage_dir) == []


def test_extra_multipart_field_is_rejected(test_client: tuple[TestClient, User, Path]) -> None:
    client, _, storage_dir = test_client
    response = client.post(
        "/api/resumes/upload",
        headers={"Authorization": f"Bearer {_token(_settings())}"},
        data={"unexpected": "value"},
        files={"file": ("resume.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert response.status_code in {400, 422}
    assert _stored_files(storage_dir) == []


def test_staging_reads_upload_in_bounded_chunks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class TrackingStream(BytesIO):
        requested_sizes: list[int] = []

        def read(self, size: int = -1) -> bytes:
            self.requested_sizes.append(size)
            assert size > 0
            return super().read(size)

    backend_root = tmp_path / "backend"
    storage_dir = backend_root / "private_storage" / "resumes"
    monkeypatch.setattr(resume_service, "BACKEND_ROOT", backend_root)
    stream = TrackingStream(_pdf_bytes())
    upload = UploadFile(filename="resume.pdf", file=stream, headers={"content-type": "application/pdf"})
    staged = resume_service._stage_upload(upload, storage_dir=storage_dir)
    try:
        assert stream.requested_sizes
        assert max(stream.requested_sizes) <= resume_service.CHUNK_SIZE_BYTES
        assert "Resume text for testing" in staged.extracted_text
    finally:
        resume_service._remove_stored_file(staged.staging_path)


def test_storage_symlink_cannot_redirect_outside_backend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    backend_root = tmp_path / "backend"
    outside = tmp_path / "outside"
    outside.mkdir()
    link = backend_root / "private_storage" / "resumes"
    link.parent.mkdir(parents=True)
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks are unavailable in this environment.")
    monkeypatch.setattr(resume_service, "BACKEND_ROOT", backend_root)
    with pytest.raises(resume_service.ResumeStorageError):
        resume_service._storage_root(link)
    assert list(outside.iterdir()) == []


def test_resolved_storage_redirect_outside_backend_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    backend_root = tmp_path / "backend"
    requested = backend_root / "private_storage" / "resumes"
    outside = tmp_path / "outside"
    original_resolve = Path.resolve

    def resolve_redirect(path: Path, *args: object, **kwargs: object) -> Path:
        if path == requested:
            return outside
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(resume_service, "BACKEND_ROOT", backend_root)
    monkeypatch.setattr(Path, "resolve", resolve_redirect)
    with pytest.raises(resume_service.ResumeStorageError):
        resume_service._storage_root(requested)


def test_commit_failure_rolls_back_and_removes_stored_file(
    test_client: tuple[TestClient, User, Path], session_mock: MagicMock
) -> None:
    client, _, storage_dir = test_client
    session_mock.commit.side_effect = OperationalError("COMMIT", {}, Exception("diagnostic"))
    response = _upload(client, _settings(), "resume.pdf", _pdf_bytes(), "application/pdf")
    assert response.status_code == 500
    assert response.json() == {"detail": "Resume upload could not be completed."}
    assert "diagnostic" not in response.text
    session_mock.rollback.assert_called_once()
    assert _stored_files(storage_dir) == []


def test_unlink_failure_is_retried_and_not_exposed(
    test_client: tuple[TestClient, User, Path],
    session_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, storage_dir = test_client
    session_mock.commit.side_effect = OperationalError("COMMIT", {}, Exception("diagnostic"))
    original_unlink = Path.unlink
    attempts = 0

    def fail_final_file_unlink(path: Path, *args: object, **kwargs: object) -> None:
        nonlocal attempts
        if path.parent == storage_dir and path.suffix == ".pdf":
            attempts += 1
            raise OSError("private filesystem detail")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_final_file_unlink)
    response = _upload(client, _settings(), "resume.pdf", _pdf_bytes(), "application/pdf")
    assert response.status_code == 500
    assert "private filesystem detail" not in response.text
    assert attempts == 3
    # Remove the deliberately orphaned file after the unlink monkeypatch is restored.
    monkeypatch.undo()
    for path in _stored_files(storage_dir):
        original_unlink(path, missing_ok=True)
