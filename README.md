# AI Resume Tailor

A lightweight Flask web application that tailors resumes to specific job descriptions using a hosted LLM (Groq API by default) and produces downloadable Word and PDF files.

## Features

- Upload your existing resume as a PDF (LinkedIn export or personal resume).
- Provide a URL to the job description you want to target.
- Automatically fetches and extracts job description text from the URL.
- Parses your resume content from the uploaded PDF.
- Sends both sources to an LLM to create a tailored resume.
- Generates downloadable tailored resume files in both `.docx` and `.pdf` formats.

## Prerequisites

- Python 3.10+
- A Groq API key (set as the environment variable `GROQ_API_KEY`). You can create a free API key at [groq.com](https://groq.com/).

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running the App

```bash
export GROQ_API_KEY="your_api_key_here"
flask --app app run --debug
```

Then open <http://localhost:5000> in your browser.

## Configuration

- `GROQ_MODEL` (optional): Override the default Groq model (`llama3-70b-8192`).

## Notes

- The application requires an Internet connection to fetch job descriptions and to call the Groq API.
- Ensure the uploaded resume is a text-based PDF (scanned PDFs without OCR will not work).
