document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('tailor-form');
    const jobUrlInput = document.getElementById('job_url');
    const resumeInput = document.getElementById('resume');
    const submitBtn = document.getElementById('submit-btn');
    const loading = document.getElementById('loading');
    const status = document.getElementById('status');
    const downloadSection = document.getElementById('download-section');
    const docxLink = document.getElementById('docx-link');
    const pdfLink = document.getElementById('pdf-link');

    let objectUrls = [];

    function resetDownloads() {
        downloadSection.classList.add('hidden');
        docxLink.removeAttribute('href');
        pdfLink.removeAttribute('href');
        docxLink.removeAttribute('download');
        pdfLink.removeAttribute('download');
        objectUrls.forEach((url) => URL.revokeObjectURL(url));
        objectUrls = [];
    }

    function setStatus(message, type = '') {
        status.textContent = message || '';
        status.className = 'status';
        if (type) {
            status.classList.add(type);
        }
    }

    function showLoading(show) {
        if (show) {
            loading.classList.remove('hidden');
            submitBtn.disabled = true;
        } else {
            loading.classList.add('hidden');
            submitBtn.disabled = false;
        }
    }

    function base64ToBlob(base64, mimeType) {
        const byteCharacters = atob(base64);
        const byteNumbers = new Array(byteCharacters.length);
        for (let i = 0; i < byteCharacters.length; i += 1) {
            byteNumbers[i] = byteCharacters.charCodeAt(i);
        }
        const byteArray = new Uint8Array(byteNumbers);
        return new Blob([byteArray], { type: mimeType });
    }

    function prepareDownload(linkElement, base64Data, filename, mimeType) {
        const blob = base64ToBlob(base64Data, mimeType);
        const url = URL.createObjectURL(blob);
        objectUrls.push(url);
        linkElement.href = url;
        linkElement.download = filename;
    }

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        setStatus('');
        resetDownloads();

        if (!jobUrlInput.value.trim()) {
            setStatus('Please enter a job description URL.', 'error');
            return;
        }

        const file = resumeInput.files[0];
        if (!file) {
            setStatus('Please upload your resume as a PDF file.', 'error');
            return;
        }

        if (file.type !== 'application/pdf' && !file.name.toLowerCase().endsWith('.pdf')) {
            setStatus('The resume must be uploaded as a PDF file.', 'error');
            return;
        }

        const formData = new FormData(form);

        try {
            showLoading(true);
            setStatus('Processing your resume. Hang tight!');

            const response = await fetch('/api/tailor', {
                method: 'POST',
                body: formData,
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Something went wrong while tailoring your resume.');
            }

            prepareDownload(
                docxLink,
                data.docx_base64,
                data.docx_filename,
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            );
            prepareDownload(
                pdfLink,
                data.pdf_base64,
                data.pdf_filename,
                'application/pdf'
            );

            downloadSection.classList.remove('hidden');
            setStatus('Success! Download your tailored resume below.', 'success');
        } catch (error) {
            console.error(error);
            setStatus(error.message || 'Failed to tailor resume. Please try again later.', 'error');
        } finally {
            showLoading(false);
        }
    });
});
