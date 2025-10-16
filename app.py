import base64
import logging
import os
import re
import uuid
from io import BytesIO
from typing import Tuple

import pdfplumber
import requests
from bs4 import BeautifulSoup
from flask import Flask, jsonify, render_template, request
from docx import Document
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from textwrap import wrap
from werkzeug.datastructures import FileStorage


class ConfigurationError(Exception):
    """Raised when the application configuration is invalid."""


class ProcessingError(Exception):
    """Raised when a recoverable error occurs during processing."""


app = Flask(__name__)
app.logger.setLevel(logging.INFO)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = os.getenv("GROQ_MODEL", "llama3-70b-8192")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/tailor", methods=["POST"])
def tailor_resume():
    try:
        job_url, resume_file = _validate_request()
        job_text = _fetch_job_description(job_url)
        resume_text = _extract_resume_text(resume_file)

        tailored_text = _generate_tailored_resume(job_text, resume_text)

        docx_bytes, pdf_bytes = _build_documents(tailored_text)
        session_id = uuid.uuid4().hex[:8]

        payload = {
            "docx_filename": f"tailored_resume_{session_id}.docx",
            "pdf_filename": f"tailored_resume_{session_id}.pdf",
            "docx_base64": base64.b64encode(docx_bytes).decode("utf-8"),
            "pdf_base64": base64.b64encode(pdf_bytes).decode("utf-8"),
        }

        return jsonify(payload), 200

    except ProcessingError as exc:
        return jsonify({"error": str(exc)}), 400
    except ConfigurationError as exc:
        return jsonify({"error": str(exc)}), 500
    except Exception as exc:  # pragma: no cover - safeguard
        app.logger.exception("Unexpected error during resume tailoring")
        return jsonify({"error": "An unexpected error occurred. Please try again."}), 500


def _validate_request() -> Tuple[str, FileStorage]:
    job_url = request.form.get("job_url", "").strip()
    resume_file = request.files.get("resume")

    if not job_url:
        raise ProcessingError("Job description URL is required.")
    if not re.match(r"^https?://", job_url):
        raise ProcessingError("Please enter a valid URL starting with http or https.")

    if resume_file is None or resume_file.filename == "":
        raise ProcessingError("Please upload a resume PDF file.")

    if not resume_file.filename.lower().endswith(".pdf"):
        raise ProcessingError("Only PDF resume uploads are supported.")

    return job_url, resume_file


def _fetch_job_description(url: str) -> str:
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
    except requests.RequestException as exc:
        app.logger.warning("Failed to fetch job description", exc_info=exc)
        raise ProcessingError("Unable to retrieve job description from the provided URL.")

    soup = BeautifulSoup(response.text, "html.parser")
    text = soup.get_text(separator="\n")
    cleaned_lines = [line.strip() for line in text.splitlines() if line.strip()]
    job_text = "\n".join(cleaned_lines)

    if not job_text:
        raise ProcessingError("The job description page did not contain readable text.")

    return _truncate_text(job_text)


def _extract_resume_text(resume_file) -> str:
    resume_bytes = resume_file.read()
    resume_file.stream.seek(0)

    try:
        with pdfplumber.open(BytesIO(resume_bytes)) as pdf:
            pages_text = [page.extract_text() or "" for page in pdf.pages]
    except Exception as exc:  # pragma: no cover - third party errors
        app.logger.warning("Failed to parse resume PDF", exc_info=exc)
        raise ProcessingError("We were unable to read text from the uploaded PDF.")

    resume_text = "\n".join(text for text in pages_text if text)

    if not resume_text.strip():
        raise ProcessingError("The uploaded resume does not contain extractable text.")

    return _truncate_text(resume_text)


def _generate_tailored_resume(job_text: str, resume_text: str) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ConfigurationError(
            "GROQ_API_KEY environment variable is not set. Please configure your API key."
        )

    prompt = (
        "You are an expert technical recruiter and career coach. "
        "Given the job description and the candidate's resume, rewrite the resume so it highlights the "
        "skills, experience, and accomplishments that are most relevant to the job. Maintain a professional "
        "tone, structured sections (Summary, Experience, Skills, Education, Certifications), and include "
        "quantitative achievements when possible. Keep content factual based on the provided resume."
    )

    messages = [
        {"role": "system", "content": prompt},
        {
            "role": "user",
            "content": (
                "Job Description:\n" + job_text + "\n\n" +
                "Candidate Resume:\n" + resume_text + "\n\n" +
                "Return the tailored resume ready for use."
            ),
        },
    ]

    payload = {
        "model": DEFAULT_MODEL,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 2000,
    }

    try:
        response = requests.post(
            GROQ_API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        app.logger.warning("LLM request failed", exc_info=exc)
        raise ProcessingError("Failed to generate tailored resume. Please try again later.")

    data = response.json()
    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        app.logger.warning("Unexpected LLM response format", exc_info=exc)
        raise ProcessingError("Received an unexpected response from the AI service.")


def _build_documents(content: str) -> Tuple[bytes, bytes]:
    docx_bytes = _build_docx(content)
    pdf_bytes = _build_pdf(content)
    return docx_bytes, pdf_bytes


def _build_docx(content: str) -> bytes:
    document = Document()
    for line in content.splitlines():
        document.add_paragraph(line)

    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer.read()


def _build_pdf(content: str) -> bytes:
    buffer = BytesIO()
    pdf_canvas = canvas.Canvas(buffer, pagesize=letter)
    _, page_height = letter
    x_margin = 72
    y_margin = 72
    line_height = 14
    max_width_chars = 90

    y_position = page_height - y_margin

    for raw_line in content.splitlines():
        lines = _wrap_text(raw_line, max_width_chars)

        for line in lines:
            if y_position < y_margin:
                pdf_canvas.showPage()
                y_position = page_height - y_margin
            pdf_canvas.drawString(x_margin, y_position, line)
            y_position -= line_height

    pdf_canvas.save()
    buffer.seek(0)
    return buffer.read()


def _wrap_text(text: str, max_chars: int):
    if not text:
        return [""]

    wrapped = wrap(text, width=max_chars)
    return wrapped or [""]


def _truncate_text(value: str, max_chars: int = 7000) -> str:
    if len(value) <= max_chars:
        return value
    return value[:max_chars] + "\n... [truncated]"


if __name__ == "__main__":  # pragma: no cover
    app.run(host="0.0.0.0", port=5000, debug=True)
