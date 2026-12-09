# Text to audiobook maker

A local desktop and browser app for the Python Hackathon project **Text to Audiobook Maker**.

## What it does

- Accepts pasted text, `.txt` files, and text-based `.pdf` files.
- Cleans common line breaks and detects chapter/section headings. If it cannot find headings, it groups paragraphs into readable parts.
- Converts each part to speech in English, Hindi, Telugu, Tamil, Kannada, Malayalam, Bengali, Marathi, Gujarati, Spanish, French, or German.
- Offers normal and slower neural narration, three voice choices per language, louder in-page MP3 playback, per-track downloads, and a ZIP download.
- Optionally creates a short extractive listening version from the opening sentences of each chapter.
- Saves conversion history and generated audio under the `conversions` folder. Past conversions can be deleted with a confirmation prompt.
- Opens in a standalone Windows desktop window, like the Community Help Request Board app.

## Run as a desktop app

1. Install Python 3.10 or newer.
2. Open this folder in VS Code.
3. Open **Terminal → New Terminal** and install the packages once:

   ```powershell
   py -m pip install -r requirements.txt
   ```

4. Double-click **Run Audiobook Maker.bat** in File Explorer. The app opens in its own window. Close the app window to stop it.

## Run in a browser instead

Double-click **Run in Browser.bat**, or from the VS Code terminal run:

```powershell
py -m streamlit run app.py
```

Then open the local address shown in the terminal, usually `http://localhost:8501`.

## Notes

- Microsoft neural voices and the Google narrator need an internet connection when generating audio. The Microsoft voices use boosted output volume.
- PDF import extracts selectable text. Scanned/image-only PDFs need OCR before import.
- Conversion history and MP3 files stay on this computer in `conversions`; this demo does not have accounts or cloud storage.
- The optional short version uses the first two sentences of each part. It is extractive and does not call a Gemini/AI service.
- The desktop window uses pywebview and may use Microsoft Edge WebView2. If the desktop shell is unavailable, the launcher opens the local app in your browser.
