# Forms and signatures in Preview (27 December 2026, branch claude/pdf-forms, committed and pushed step by step)

## Where it stands (to go on from here)
- `kiteapps/pdfform.py` (reading a form, putting values in, drawing and saving) and `kiteapps/signatures.py` (the art and its store): written, tried by hand.
- `kiteapps/preview.py`: pages turned in the file, document-level things kept when pages move, `History.amend`.
- Next: `kiteapps/formview.py` (GTK: the fields on the page, marks that are moved), `kiteapps/signing.py` (the menu and the dialog), kite-preview itself (PdfWriter, Renderer, state = pages, annots, values), tests, PREVIEW.md, pictures.
