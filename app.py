import io
import os
import zipfile
from flask import Flask, render_template, request, send_file, jsonify
from PIL import Image
import fitz  # PyMuPDF
from pypdf import PdfReader, PdfWriter

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # Support up to 50MB uploads

@app.route('/')
def index():
    return render_template('index.html')

# 1. MERGE PDF
@app.route('/api/merge', methods=['POST'])
def merge_pdf():
    try:
        files = request.files.getlist('files')
        if not files or len(files) < 2:
            return jsonify({'error': 'Please select at least 2 PDF files to merge.'}), 400

        writer = PdfWriter()
        for file in files:
            reader = PdfReader(file)
            for page in reader.pages:
                writer.add_page(page)

        output = io.BytesIO()
        writer.write(output)
        output.seek(0)
        return send_file(output, as_attachment=True, download_name="merged.pdf", mimetype='application/pdf')
    except Exception as e:
        return jsonify({'error': f'Failed to merge: {str(e)}'}), 500

# 2. JPG TO PDF (Supports multiple images)
@app.route('/api/jpg-to-pdf', methods=['POST'])
def jpg_to_pdf():
    try:
        files = request.files.getlist('images')
        if not files or files[0].filename == '':
            return jsonify({'error': 'Please upload at least one image.'}), 400

        image_list = []
        for file in files:
            img = Image.open(file).convert('RGB')
            image_list.append(img)

        output = io.BytesIO()
        # Save first image and append the rest as additional PDF pages
        image_list[0].save(output, format='PDF', save_all=True, append_images=image_list[1:])
        output.seek(0)
        return send_file(output, as_attachment=True, download_name="converted_images.pdf", mimetype='application/pdf')
    except Exception as e:
        return jsonify({'error': f'Failed to convert: {str(e)}'}), 500

# 3. PDF TO JPG (Returns single JPG or a ZIP if multi-page)
@app.route('/api/pdf-to-jpg', methods=['POST'])
def pdf_to_jpg():
    try:
        file = request.files.get('file')
        if not file or file.filename == '':
            return jsonify({'error': 'Please upload a PDF file.'}), 400

        doc = fitz.open(stream=file.read(), filetype="pdf")
        
        if len(doc) == 0:
            return jsonify({'error': 'PDF contains no pages.'}), 400

        # If single page, return direct JPG
        if len(doc) == 1:
            pix = doc[0].get_pixmap(dpi=150)
            output = io.BytesIO(pix.tobytes("jpeg"))
            output.seek(0)
            return send_file(output, as_attachment=True, download_name="page_1.jpg", mimetype='image/jpeg')

        # If multiple pages, zip all images
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for page_index in range(len(doc)):
                page = doc[page_index]
                pix = page.get_pixmap(dpi=150)
                zip_file.writestr(f"page_{page_index + 1}.jpg", pix.tobytes("jpeg"))

        zip_buffer.seek(0)
        return send_file(zip_buffer, as_attachment=True, download_name="pdf_pages.zip", mimetype='application/zip')
    except Exception as e:
        return jsonify({'error': f'Failed to extract images: {str(e)}'}), 500

# 4. EDIT PDF (Add Text / Watermark / Notes to pages)
@app.route('/api/edit', methods=['POST'])
def edit_pdf():
    try:
        file = request.files.get('file')
        text_to_add = request.form.get('text', '').strip()
        font_size = int(request.form.get('fontSize', 20))
        position = request.form.get('position', 'top') # 'top' or 'center'

        if not file or not text_to_add:
            return jsonify({'error': 'PDF file and text content are required.'}), 400

        doc = fitz.open(stream=file.read(), filetype="pdf")

        for page in doc:
            rect = page.rect
            if position == 'top':
                point = fitz.Point(50, 50)
            else: # Center watermark style
                point = fitz.Point(rect.width / 4, rect.height / 2)

            page.insert_text(
                point,
                text_to_add,
                fontsize=font_size,
                color=(0.9, 0.1, 0.1) if position != 'top' else (0.1, 0.1, 0.1),
                overlay=True
            )

        output = io.BytesIO(doc.tobytes())
        output.seek(0)
        return send_file(output, as_attachment=True, download_name="edited_document.pdf", mimetype='application/pdf')
    except Exception as e:
        return jsonify({'error': f'Failed to edit PDF: {str(e)}'}), 500

# 5. LOCK / PROTECT PDF
@app.route('/api/lock', methods=['POST'])
def lock_pdf():
    try:
        file = request.files.get('file')
        password = request.form.get('password')

        if not file or not password:
            return jsonify({'error': 'PDF and password are required.'}), 400

        reader = PdfReader(file)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        writer.encrypt(password)
        output = io.BytesIO()
        writer.write(output)
        output.seek(0)
        return send_file(output, as_attachment=True, download_name="locked_document.pdf", mimetype='application/pdf')
    except Exception as e:
        return jsonify({'error': f'Failed to lock: {str(e)}'}), 500

# 6. UNLOCK PDF
@app.route('/api/unlock', methods=['POST'])
def unlock_pdf():
    try:
        file = request.files.get('file')
        password = request.form.get('password')

        if not file or not password:
            return jsonify({'error': 'PDF and password are required.'}), 400

        reader = PdfReader(file)
        if reader.is_encrypted:
            success = reader.decrypt(password)
            if success == 0:
                return jsonify({'error': 'Incorrect password. Could not decrypt PDF.'}), 400

        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        output = io.BytesIO()
        writer.write(output)
        output.seek(0)
        return send_file(output, as_attachment=True, download_name="unlocked_document.pdf", mimetype='application/pdf')
    except Exception as e:
        return jsonify({'error': f'Failed to unlock: {str(e)}'}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)