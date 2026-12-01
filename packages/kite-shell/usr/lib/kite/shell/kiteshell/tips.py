"""Tooltips for text the shell had to cut ("…"): Start's tiles, the rows of
quick settings' choosers, the notification list, Task view's desktop names,
the desktop's icons (A2-6, A5-20).

    tips.when_cut(widget, label)          the label's full text as WIDGET's
                                          tooltip, only while it is cut
    tips.when_cut(widget, label, text)    TEXT in place of the label's own

The check is made when GTK asks for a tooltip (the pointer rests on the
widget), never before: nothing is measured or kept while nothing is pointed
at.
"""


def when_cut(widget, label, text=None):
    """Show TEXT (or LABEL's text) as WIDGET's tooltip whenever LABEL is
    ellipsised or wraps to fewer lines than its text needs."""
    widget.set_has_tooltip(True)
    widget.kite_tip_label = label
    widget.kite_tip_text = text
    if not getattr(widget, "kite_tip_handler", 0):
        widget.kite_tip_handler = widget.connect("query-tooltip", _on_query)


def _on_query(widget, _x, _y, _keyboard, tooltip):
    label = getattr(widget, "kite_tip_label", None)
    if label is None:
        return False
    text = widget.kite_tip_text or label.get_text()
    if not text or not is_cut(label):
        return False
    tooltip.set_text(text)
    return True


def is_cut(label):
    """Whether LABEL shows less than its whole text."""
    try:
        layout = label.get_layout()
    except (AttributeError, TypeError):
        return False
    return layout is not None and bool(layout.is_ellipsized())
