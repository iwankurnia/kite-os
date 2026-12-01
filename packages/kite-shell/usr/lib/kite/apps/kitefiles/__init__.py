"""KiteOS Files: the file manager.

GTK-free modules (tested by tests/shell/test_files_*.py without a screen):
  names     sizes, sorting, conflict names, path-bar parts, clipboard text,
            bookmarks and XDG user folders
  engine    the copy / move engine (background thread, conflicts, errors,
            temporary names, never follows a symlink)
  trash     the freedesktop trash (trash, list, restore, empty)
  search    the recursive name search
  archive   bsdtar commands (list, extract, compress)
  thumbs    the freedesktop thumbnail cache (GdkPixbuf, no GTK)

GTK modules: app (the Gtk.Application), window, sidebar, view, jobs (progress
card and the questions a copy asks), dialogs.
"""
