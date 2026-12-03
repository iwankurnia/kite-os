# Preview (kite-preview)

KiteOS 2.x's viewer for pictures and PDFs: one app, shown as **Preview** in Start, and the
default for every picture type and for PDFs. It replaces the Images app (`kite-images`,
removed 2026-12-03); `kite-images` is still a command that starts Preview, so older pins,
scripts and habits keep working.

## Research: what a "preview" app is for

The owner asked for something like the viewer on a Mac (2026-12-03). That kind of app is
not just a picture viewer. It is the place where everyday files are *looked at and lightly
worked on*, without opening a heavy editor:

- **One window for pictures and PDFs.** A picture opens with the others in its folder;
  a PDF opens with a sidebar of page thumbnails.
- **Light editing, not an editor.** Pictures can be cropped, turned, flipped, resized and
  have their colours adjusted (exposure, contrast, saturation). Markup goes on top:
  pen, lines, arrows, boxes, ovals and text.
- **PDF work.** Search the text, select and copy it, highlight, underline and strike out,
  add notes, and turn, delete, reorder or insert pages, including pages from another PDF.
- **An Inspector.** The file's size, dimensions, dates, page size and camera details.
- **Export to another format.** Save a copy as PNG, JPEG, WebP, TIFF, BMP or PDF.
- **Slideshow and full screen.**
- **Share, print, sign and fill in forms.** These are on the Mac too; see "Later" below.

Preview is a KiteOS app. It uses the KiteOS toolkit (`kiteui`), its colours, icons and
words. No other company's names, artwork or wording are copied.

## What v1 does

| Area | In v1 |
|---|---|
| Opening | Pictures (JPEG, PNG, GIF with animation, WebP, BMP, TIFF, SVG, ICO, AVIF if the loader is present, PPM) and PDFs, including password-protected PDFs (it asks for the password). The file's first bytes decide the type, then its extension. One running app; each file opens in its own window. A picture opens with the rest of its folder in the sidebar. |
| Sidebar (F9) | Folder pictures, or PDF page thumbnails drawn only while they are visible. |
| Zoom | Fit, actual size, width (PDF), whole page (PDF), Ctrl + / −, and a menu on the zoom label. Pages are drawn again at the new size. In a PDF with portrait and landscape pages, Width and Page fit each page on its own, so every page fills the view; a zoom you choose is one size for every page. |
| Picture edits | Crop to a selection (with handles and a size label), turn, flip, resize (by pixels, percentage or a preset, aspect kept), colour adjust (exposure, contrast, saturation, black and white). |
| Picture markup | Select, pen, line, arrow, box, oval, text; three widths, six colours. |
| PDF markup | Select text and copy it, highlight (four colours), underline and strike out (in the markup colours), notes of several lines. |
| PDF pages | Turn, delete, move up or down, drag to reorder, insert pages from another PDF. |
| Search (Ctrl+F) | Every match on every page, "n of N", next and previous, all matches tinted and the current one stronger. |
| Inspector (Ctrl+I) | Size, dimensions, dates, PDF title, author, page count and page size, and camera details read from the picture's EXIF. |
| Export (Ctrl+E) | PNG, JPEG (quality), WebP, TIFF, BMP and PDF (one page per picture). |
| Slideshow (F5) | The folder's pictures or the PDF's pages on black, with a set time per slide. |
| Full screen (F11) | GTK 3 does not lay out a full-screen window's title bar, so a slim bar stands in for it: it slides in when the pointer reaches the top (over the markup bar too) with the name, the page and **Leave full screen**, and goes once the pointer moves down. |
| An empty window | Shows only "Nothing open": no sidebar and no Inspector. Opening a file while it is up uses that window. |
| Undo | Every change can be undone and redone (Ctrl+Z, Ctrl+Shift+Z / Ctrl+Y). |
| A picture it cannot read | Says so on the page ("Can't open this picture" and a few words why, never the path); the edit buttons go grey, and the arrows and the sidebar still go to the other pictures. Its thumbnail is a fixed broken-picture tile, never decoded again. |
| Narrow windows | Below about 820 px the Inspector folds away, and below 640 px the sidebar too (the settings stay as they were); the rotate and zoom buttons leave the title bar, and the facts under the title drop the picture size first. |
### Saving: nothing is overwritten silently

- Changes stay in the window until **Save** (Ctrl+S). The subtitle says "Edited" until then.
- Closing the window, or moving to another picture, with unsaved changes asks:
  *Save the changes to "x"?*, with **Don't save** at the left, apart from **Cancel** and
  **Save**. Home and End ask too, as every move to another picture does.
- **Export** always asks for a name. If the file exists, the file chooser asks before
  replacing it.
- Every write goes to a temporary file next to the original, then is renamed over it, so a
  failed write never leaves half a file.
- Saving a picture in a format that cannot be written (for example SVG or GIF) opens Export
  instead.
- Re-saving a JPEG does not keep its EXIF block. The Inspector still shows it before saving.
- Moving a picture to the Trash (Delete) can be undone from the Trash.

### How PDFs are written

- **Annotations** (highlights, underlines, strike-outs and notes) are written as real PDF
  annotations, so other PDF readers show them and they can be edited there too.
  - They go in through **qpdf's JSON update**. Preview reads the file's page objects with
    `qpdf --json=2` and adds new annotation objects. It then extends each page's `/Annots`
    list and writes the file with `--update-from-json`.
  - The rest of the file is copied as it was.
  - Poppler's GLib binding cannot be used for text markup: from Python its
    highlight, underline and strike-out constructors abort the process with a double free
    (checked in the VM on 2026-12-03). Poppler is used only for notes, and only when qpdf is
    missing.
- **Page changes** (moving, turning, deleting and inserting pages) also go through `qpdf
  --pages`, which copies the pages themselves. Text stays text, and links, fonts and form
  fields survive.
- **Without qpdf**, or with a password-protected PDF:
  - if the only change is notes, Poppler writes them;
  - for anything else, the pages are drawn again into a new PDF through cairo. The text
    survives, but links and form fields do not.

qpdf is in kite-shell's Depends (153 KB to download, 341 KB installed; `libqpdf30` is
already on the ISO for cups-filters).

## Later (not in v1)

- Print from Preview. For now, print a PDF from the Files app.
- A share menu: send to a phone over Bluetooth, attach to an email.
- Signatures, filling in PDF forms and form-field editing.
- Merging PDFs by dropping one sidebar onto another window (inserting pages from a file
  works now).
- Passwords on export, and PDF compression or "reduce file size".
- Shape recognition for drawings, a loupe and a measuring tool.
- Batch work on many pictures at once (resize or convert a folder).
- Keeping EXIF when a JPEG is re-saved.

## Battery

- Nothing runs while Preview is open and idle. There is no polling and no timer, apart
  from these:
  - the frame timer of an animated GIF, only while one is shown;
  - the slideshow's own timer, only while a slideshow runs, and a one-off timer that hides
    the pointer 1.5 s after it last moved there;
  - a one-off timer that hides a short notice.
- The pointer is followed in full screen only as GTK reports its moves; nothing runs while it
  is still.
- A thumbnail that cannot be drawn is remembered and never decoded again (it was decoded on
  every scroll before the 2026-12-03 audit).
- PDF pages and thumbnails are drawn **only when they are visible**:
  - each window has one worker thread with its own copy of the PDF;
  - each request replaces the last one, so scrolling quickly does not queue work for pages
    already gone;
  - up to 16 drawn pages and 400 thumbnails are kept, and the rest are dropped.
- Folder thumbnails come from the shared thumbnail list (`kiteapps.imglist`), drawn lazily.
- Preview runs as its own process, not inside `kite-apphost`. A bad PDF that crashes Poppler
  then takes only Preview down.
  - Cost: one more Python process while Preview is open (its memory was not measured).
  - The process ends when its last window closes.
- What it costs on battery while viewing has not been measured on the Chromebook. Only the
  device can tell.

## Keys

| Key | Does |
|---|---|
| Ctrl+O | Open |
| Ctrl+S | Save |
| Ctrl+Shift+S, Ctrl+E | Export |
| Ctrl+Z / Ctrl+Shift+Z, Ctrl+Y | Undo / redo |
| Ctrl+C | Copy the selection (picture part or PDF text) |
| Ctrl+L / Ctrl+R | Turn left / right |
| Ctrl+K | Crop to the selection |
| Ctrl+I | Inspector |
| Ctrl+F | Search a PDF |
| Ctrl+Shift+A | Markup toolbar |
| Ctrl+0 / Ctrl+9 | Actual size / fit |
| Ctrl + / Ctrl − | Zoom in / out |
| Ctrl+W | Close the window |
| F5 | Slideshow |
| F9 | Sidebar |
| F11 | Full screen |
| Esc | Leave full screen or the slideshow, or close the search bar |
| Left / Right, Page Up / Down | Previous / next picture or page |
| Home / End | First / last |
| Delete | Picture: move it to the Trash. PDF sidebar: delete the chosen pages |
| S, D, L, A, R, O, T (markup bar shown, picture) | Select, pen, line, arrow, rectangle, oval, text |
| S, H, U, K, N (markup bar shown, PDF) | Select text, highlight, underline, strike out, note |
| Tab, then Left / Right | Reach the tool group and move along it; Space chooses |
| Ctrl+Enter | Keep a note (Enter starts a new line in it) |

## Files

- `packages/kite-shell/usr/lib/kite/apps/kite-preview`: the app (GTK 3, Poppler, cairo).
- `packages/kite-shell/usr/lib/kite/apps/kiteapps/preview.py`: everything without a screen.
  - What a file is, settings (`~/.config/kite/preview.json`), export choices, crop and
    resize maths, colour tables, the edit history.
  - PDF page lists, the qpdf commands and annotation objects, coordinates, search order, and
    a small EXIF reader.
- `packages/kite-shell/usr/share/kite/apps/preview.css`: its styling. All colours are
  theme names, so dark mode needs nothing extra.
- `packages/kite-shell/usr/share/applications/kite-preview.desktop`: the Start entry and
  MIME types. `etc/xdg/mimeapps.list` makes it the default.
- Icons, in the KiteOS theme (`artwork/icons/kite-icons.py`):
  - `kite-preview`: a page behind a coral picture. `kite-images`, `image-viewer` and
    `org.xfce.ristretto` are now aliases of it.
  - The `kite-preview-*-symbolic` tool icons, drawn on the 16-pixel grid like the rest.
- `tests/shell/test_apps_preview.py`: tests for all of the above.
